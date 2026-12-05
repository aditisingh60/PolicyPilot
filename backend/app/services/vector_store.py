"""Persistent ChromaDB vector database service with strict citation metadata."""

from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from app.core.config import Settings, get_settings
from app.core.exceptions import PolicyPilotError, ValidationDomainError
from app.core.logging import get_logger
from app.models.document import ChunkingStrategy, DocumentChunk, RetrievedChunk
from app.utils.file_utils import ensure_directory

if TYPE_CHECKING:
    from chromadb.api.models.Collection import Collection

logger = get_logger("vector_store")


class VectorStoreService:
    """Manages persistent ChromaDB collections, chunk upserts, retrieval, and deletion."""

    def __init__(
        self,
        settings: Settings | None = None,
        persist_directory: Optional[str] = None,
        collection_name: Optional[str] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.persist_directory = persist_directory or self.settings.chroma_persist_directory
        self.collection_name = collection_name or self.settings.chroma_collection_name
        ensure_directory(Path(self.persist_directory))
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            import chromadb

            self._client = chromadb.PersistentClient(path=str(self.persist_directory))
        return self._client

    def get_or_create_collection(
        self, collection_name: Optional[str] = None
    ) -> "Collection":
        """Return an existing ChromaDB collection or create one using cosine distance."""
        name = collection_name or self.collection_name
        return self._get_client().get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    def reset_collection(self, collection_name: Optional[str] = None) -> None:
        """Delete and recreate a collection (useful for isolated benchmark runs)."""
        name = collection_name or self.collection_name
        try:
            self._get_client().delete_collection(name=name)
        except Exception:
            pass
        self.get_or_create_collection(name)

    def upsert_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: List[List[float]],
        collection_name: Optional[str] = None,
        batch_size: int = 200,
    ) -> int:
        """Persist document chunks, embeddings, and citation metadata into ChromaDB."""
        if not chunks:
            return 0
        if len(chunks) != len(embeddings):
            raise ValidationDomainError(
                "Chunks count must match embeddings count.",
                details={"chunks": len(chunks), "embeddings": len(embeddings)},
            )

        try:
            collection = self.get_or_create_collection(collection_name)
            total = len(chunks)
            for start in range(0, total, batch_size):
                batch_chunks = chunks[start : start + batch_size]
                batch_embeddings = embeddings[start : start + batch_size]
                collection.upsert(
                    ids=[c.chunk_id for c in batch_chunks],
                    embeddings=batch_embeddings,
                    documents=[c.text for c in batch_chunks],
                    metadatas=[c.to_chroma_metadata() for c in batch_chunks],
                )
            logger.info(
                "Upserted %d chunks into Chroma collection '%s'",
                total,
                collection_name or self.collection_name,
            )
            return total
        except ValidationDomainError:
            raise
        except Exception as exc:
            raise PolicyPilotError(
                f"Failed to upsert chunks into ChromaDB: {exc}",
                error_code="VECTOR_STORE_UPSERT_ERROR",
            ) from exc

    def similarity_search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        document_ids: Optional[List[str]] = None,
        chunking_strategy: Optional[ChunkingStrategy] = None,
        page_numbers: Optional[List[int]] = None,
        collection_name: Optional[str] = None,
    ) -> List[RetrievedChunk]:
        """Search ChromaDB by vector similarity and return RetrievedChunk objects."""
        if top_k < 1:
            raise ValidationDomainError("top_k must be at least 1.")
        if not query_embedding:
            raise ValidationDomainError("query_embedding cannot be empty.")

        collection = self.get_or_create_collection(collection_name)
        total_items = collection.count()
        if total_items == 0:
            return []

        where_filter = self._build_where_filter(
            document_ids=document_ids,
            chunking_strategy=chunking_strategy,
            page_numbers=page_numbers,
        )

        # Bound n_results by matching subset size or total collection count
        if where_filter is not None:
            matching = collection.get(where=where_filter, include=[])
            available = len(matching.get("ids", []))
            if available == 0:
                return []
            n_results = min(top_k, available)
        else:
            n_results = min(top_k, total_items)

        try:
            result = collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            raise PolicyPilotError(
                f"ChromaDB similarity search failed: {exc}",
                error_code="VECTOR_STORE_QUERY_ERROR",
            ) from exc

        ids = (result.get("ids") or [[]])[0]
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        retrieved: List[RetrievedChunk] = []
        for idx, chunk_id in enumerate(ids):
            meta = metas[idx] or {}
            doc_text = docs[idx] or str(meta.get("original_text", ""))
            distance = float(distances[idx]) if idx < len(distances) else 1.0
            similarity = max(0.0, min(1.0, 1.0 - distance))

            chunk = self._chunk_from_record(chunk_id=chunk_id, text=doc_text, meta=meta)
            retrieved.append(
                RetrievedChunk(
                    chunk=chunk,
                    similarity_score=round(similarity, 6),
                    distance=round(distance, 6),
                )
            )
        return retrieved

    def list_chunks(
        self,
        document_ids: Optional[List[str]] = None,
        chunking_strategy: Optional[ChunkingStrategy] = None,
        page_numbers: Optional[List[int]] = None,
        collection_name: Optional[str] = None,
    ) -> List[DocumentChunk]:
        """Fetch stored chunks matching optional metadata filters for keyword/hybrid scoring."""
        collection = self.get_or_create_collection(collection_name)
        if collection.count() == 0:
            return []

        where_filter = self._build_where_filter(
            document_ids=document_ids,
            chunking_strategy=chunking_strategy,
            page_numbers=page_numbers,
        )
        result = collection.get(
            where=where_filter,
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        docs = result.get("documents") or []
        metas = result.get("metadatas") or []

        chunks = [
            self._chunk_from_record(
                chunk_id=chunk_id,
                text=docs[idx] if idx < len(docs) else "",
                meta=metas[idx] if idx < len(metas) else {},
            )
            for idx, chunk_id in enumerate(ids)
        ]
        chunks.sort(key=lambda c: (c.document_id, c.page_number, c.paragraph_number, c.chunk_id))
        return chunks

    def get_document_chunks(
        self,
        document_id: str,
        collection_name: Optional[str] = None,
    ) -> List[DocumentChunk]:
        """Retrieve all stored chunks, original texts, and metadata for a document."""
        collection = self.get_or_create_collection(collection_name)
        if collection.count() == 0:
            return []

        result = collection.get(
            where={"document_id": document_id},
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        docs = result.get("documents") or []
        metas = result.get("metadatas") or []

        chunks = [
            self._chunk_from_record(
                chunk_id=chunk_id,
                text=docs[idx] if idx < len(docs) else "",
                meta=metas[idx] if idx < len(metas) else {},
            )
            for idx, chunk_id in enumerate(ids)
        ]
        chunks.sort(key=lambda c: (c.page_number, c.paragraph_number, c.chunk_id))
        return chunks

    def delete_document(
        self,
        document_id: str,
        collection_name: Optional[str] = None,
    ) -> int:
        """Delete all vectors belonging to document_id and return deleted count."""
        collection = self.get_or_create_collection(collection_name)
        if collection.count() == 0:
            return 0

        existing = collection.get(where={"document_id": document_id}, include=[])
        existing_ids = existing.get("ids") or []
        if not existing_ids:
            return 0

        collection.delete(where={"document_id": document_id})
        logger.info(
            "Deleted %d vector(s) for document_id='%s' from '%s'",
            len(existing_ids),
            document_id,
            collection_name or self.collection_name,
        )
        return len(existing_ids)

    @staticmethod
    def _build_where_filter(
        document_ids: Optional[List[str]],
        chunking_strategy: Optional[ChunkingStrategy],
        page_numbers: Optional[List[int]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Build a ChromaDB metadata filter from optional document, strategy, and page constraints."""
        clauses: List[Dict[str, Any]] = []
        if document_ids:
            if len(document_ids) == 1:
                clauses.append({"document_id": document_ids[0]})
            else:
                clauses.append({"document_id": {"$in": document_ids}})
        if chunking_strategy is not None:
            clauses.append({"chunking_strategy": chunking_strategy.value})
        if page_numbers:
            if len(page_numbers) == 1:
                clauses.append({"page_number": int(page_numbers[0])})
            else:
                clauses.append({"page_number": {"$in": [int(p) for p in page_numbers]}})

        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    @staticmethod
    def _chunk_from_record(
        chunk_id: str,
        text: str,
        meta: Dict[str, Any],
    ) -> DocumentChunk:
        """Reconstruct a validated DocumentChunk from a ChromaDB record."""
        original_text = str(meta.get("original_text") or text)
        return DocumentChunk(
            chunk_id=str(meta.get("chunk_id") or chunk_id),
            document_id=str(meta.get("document_id", "")),
            document_name=str(meta.get("document_name", "")),
            page_number=int(meta.get("page_number", 1)),
            section_heading=str(meta.get("section_heading", "Unknown")),
            paragraph_number=int(meta.get("paragraph_number", 1)),
            chunking_strategy=ChunkingStrategy(
                str(meta.get("chunking_strategy", ChunkingStrategy.SECTION_AWARE.value))
            ),
            original_text=original_text,
            text=text or original_text,
            token_estimate=max(1, int(meta.get("token_estimate", 1))),
        )
