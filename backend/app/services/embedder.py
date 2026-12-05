"""Embedding generation service backed by Sentence Transformers."""

from threading import Lock
from typing import TYPE_CHECKING, Dict, List

from app.core.config import Settings, get_settings
from app.core.exceptions import PolicyPilotError, ValidationDomainError
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = get_logger("embedder")

_MODEL_CACHE: Dict[str, "SentenceTransformer"] = {}
_MODEL_LOCK = Lock()


class EmbeddingService:
    """Reusable Sentence Transformers embedding service with batching and L2 normalization."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.embedding_model_name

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

                # Prefer local cache first to avoid unnecessary HF Hub round-trips,
                # falling back to online download if not yet cached.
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
