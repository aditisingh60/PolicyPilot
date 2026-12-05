"""Embedding generation service with Sentence Transformers and low-memory ONNX backends."""

import os
from functools import cached_property
from threading import Lock
from typing import TYPE_CHECKING, Any, Dict, List

import numpy as np

from app.core.config import Settings, get_settings
from app.core.exceptions import PolicyPilotError, ValidationDomainError
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = get_logger("embedder")

_MODEL_CACHE: Dict[str, Any] = {}
_MODEL_LOCK = Lock()


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize a 2D array row-wise with zero-division protection."""
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return vectors / norms


def _build_low_mem_onnx_embedder() -> Any:
    """Create a single-threaded, arena-free ONNX MiniLM-L6-v2 embedder for 512MB containers."""
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    class _LowMemONNXMiniLM(ONNXMiniLM_L6_V2):
        @cached_property
        def model(self) -> Any:
            so = self.ort.SessionOptions()
            so.log_severity_level = 3
            so.intra_op_num_threads = 1
            so.inter_op_num_threads = 1
            so.enable_cpu_mem_arena = False
            so.enable_mem_pattern = False
            so.graph_optimization_level = self.ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            return self.ort.InferenceSession(
                os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "model.onnx"),
                providers=["CPUExecutionProvider"],
                sess_options=so,
            )

    return _LowMemONNXMiniLM(preferred_providers=["CPUExecutionProvider"])


class EmbeddingService:
    """Reusable embedding service supporting ONNX Runtime and Sentence Transformers."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.embedding_model_name

    def _resolve_backend(self) -> str:
        configured = self.settings.embedding_backend.strip().lower()
        if configured in {"onnx", "sentence_transformers"}:
            if configured == "onnx" and "all-minilm-l6-v2" not in self.model_name.lower():
                return "sentence_transformers"
            return configured
        # auto: use ONNX MiniLM-L6-v2 in production to avoid PyTorch RAM overhead
        if (
            self.settings.environment.strip().lower() == "production"
            and "all-minilm-l6-v2" in self.model_name.lower()
        ):
            return "onnx"
        return "sentence_transformers"

    def _get_onnx_model(self) -> Any:
        cache_key = "onnx::all-MiniLM-L6-v2"
        with _MODEL_LOCK:
            cached = _MODEL_CACHE.get(cache_key)
            if cached is not None:
                return cached
            try:
                embedder = _build_low_mem_onnx_embedder()
                _MODEL_CACHE[cache_key] = embedder
                logger.info("Initialized low-memory ONNX embedding backend for %s", self.model_name)
                return embedder
            except Exception as exc:
                raise PolicyPilotError(
                    f"Failed to initialize ONNX embedding model '{self.model_name}': {exc}",
                    error_code="EMBEDDING_MODEL_LOAD_ERROR",
                    details={"model_name": self.model_name, "backend": "onnx"},
                ) from exc

    def _get_model(self) -> "SentenceTransformer":
        """Lazy-load and cache the SentenceTransformer model to minimize startup memory."""
        with _MODEL_LOCK:
            cached = _MODEL_CACHE.get(self.model_name)
            if cached is not None:
                return cached

            try:
                import torch
                from sentence_transformers import SentenceTransformer

                torch.set_num_threads(1)

                try:
                    model = SentenceTransformer(
                        self.model_name, device="cpu", local_files_only=True
                    )
                except Exception:
                    model = SentenceTransformer(self.model_name, device="cpu")
                _MODEL_CACHE[self.model_name] = model
                logger.info("Loaded SentenceTransformer model: %s", self.model_name)
                return model
            except Exception as exc:
                raise PolicyPilotError(
                    f"Failed to load embedding model '{self.model_name}': {exc}",
                    error_code="EMBEDDING_MODEL_LOAD_ERROR",
                    details={"model_name": self.model_name},
                ) from exc

    @property
    def embedding_dimension(self) -> int:
        """Return vector dimensionality of the configured embedding model."""
        if self._resolve_backend() == "onnx":
            return 384
        model = self._get_model()
        if hasattr(model, "get_embedding_dimension"):
            dim = model.get_embedding_dimension()
        else:
            dim = model.get_sentence_embedding_dimension()
        return int(dim) if dim is not None else 384

    def embed_texts(
        self,
        texts: List[str],
        batch_size: int = 32,
        normalize: bool = True,
    ) -> List[List[float]]:
        """Encode a list of passages into dense (optionally L2-normalized) vectors."""
        if not texts:
            return []
        cleaned = [t.strip() for t in texts]
        if any(not t for t in cleaned):
            raise ValidationDomainError(
                "Cannot generate embeddings for empty text entries.",
                details={"total_texts": len(texts)},
            )
        if batch_size < 1:
            raise ValidationDomainError("batch_size must be at least 1.")

        try:
            if self._resolve_backend() == "onnx":
                onnx_model = self._get_onnx_model()
                micro_batch = min(batch_size, 2)
                rows: List[np.ndarray] = []
                for idx in range(0, len(cleaned), micro_batch):
                    encoded = onnx_model(cleaned[idx : idx + micro_batch])
                    rows.extend(encoded)
                arr = np.asarray(rows, dtype=np.float32)
                if normalize:
                    arr = _l2_normalize(arr)
                return [[float(val) for val in row] for row in arr]

            model = self._get_model()
            vectors = model.encode(
                cleaned,
                batch_size=batch_size,
                normalize_embeddings=normalize,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            return [[float(val) for val in row] for row in vectors]
        except PolicyPilotError:
            raise
        except Exception as exc:
            raise PolicyPilotError(
                f"Embedding generation failed: {exc}",
                error_code="EMBEDDING_GENERATION_ERROR",
                details={"model_name": self.model_name, "count": len(texts)},
            ) from exc

    def embed_query(self, query: str, normalize: bool = True) -> List[float]:
        """Encode a single natural-language query into a dense vector."""
        cleaned = query.strip()
        if not cleaned:
            raise ValidationDomainError("Query text cannot be empty for embedding.")
        return self.embed_texts([cleaned], batch_size=1, normalize=normalize)[0]
