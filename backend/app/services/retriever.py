"""Retrieval engine supporting semantic, metadata-filtered, and BM25+RRF hybrid search."""

import math
import re
from collections import Counter
from typing import Dict, List, Optional

from app.core.config import Settings, get_settings
from app.core.exceptions import ValidationDomainError
from app.models.document import ChunkingStrategy, DocumentChunk, RetrievedChunk
from app.models.query import RetrievalMode
from app.services.embedder import EmbeddingService
from app.services.vector_store import VectorStoreService

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*", re.IGNORECASE)


def _tokenize_for_bm25(text: str) -> List[str]:
    """Tokenize text preserving policy identifiers (e.g., 1.2.3, 116-283, 6.2)."""
    return [tok.lower() for tok in _TOKEN_RE.findall(text) if len(tok) > 1]


def _bm25_scores(
    query: str,
    chunks: List[DocumentChunk],
    k1: float = 1.5,
    b: float = 0.75,
) -> Dict[str, float]:
    """Compute Okapi BM25 scores over candidate chunks."""
    if not chunks:
        return {}

    query_tokens = _tokenize_for_bm25(query)
    if not query_tokens:
        return {c.chunk_id: 0.0 for c in chunks}

    doc_tokens: Dict[str, List[str]] = {}
    doc_freqs: Counter[str] = Counter()
    total_len = 0

    for chunk in chunks:
        searchable = f"{chunk.section_heading} {chunk.original_text}"
        tokens = _tokenize_for_bm25(searchable)
        doc_tokens[chunk.chunk_id] = tokens
        total_len += len(tokens)
        for unique_tok in set(tokens):
            doc_freqs[unique_tok] += 1

    n_docs = len(chunks)
    avgdl = total_len / max(1, n_docs)

    scores: Dict[str, float] = {}
    for chunk in chunks:
        tokens = doc_tokens[chunk.chunk_id]
        dl = len(tokens)
        tf_counts = Counter(tokens)
        score = 0.0
        for q_tok in query_tokens:
            df = doc_freqs.get(q_tok, 0)
            if df == 0:
                continue
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            tf = tf_counts.get(q_tok, 0)
            if tf == 0:
                continue
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * ((tf * (k1 + 1.0)) / denom)
        scores[chunk.chunk_id] = score

    return scores


class RetrieverService:
    """Retrieves top-k policy chunks via semantic, metadata-filtered, or RRF hybrid search."""

    def __init__(
        self,
        settings: Settings | None = None,
        embedder: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStoreService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or EmbeddingService(self.settings)
        self.vector_store = vector_store or VectorStoreService(self.settings)

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        document_ids: Optional[List[str]] = None,
        chunking_strategy: Optional[ChunkingStrategy] = None,
        mode: RetrievalMode = RetrievalMode.SEMANTIC,
        section_filter: Optional[str] = None,
        page_numbers: Optional[List[int]] = None,
        collection_name: Optional[str] = None,
        rrf_k: int = 60,
        semantic_weight: float = 0.6,
        keyword_weight: float = 0.4,
    ) -> List[RetrievedChunk]:
        """Retrieve ranked policy chunks using the specified retrieval mode and filters."""
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValidationDomainError("Retrieval query cannot be empty.")
        if top_k < 1:
            raise ValidationDomainError("top_k must be at least 1.")

        if mode == RetrievalMode.SEMANTIC:
            return self._semantic_retrieve(
                query=cleaned_query,
                top_k=top_k,
                document_ids=document_ids,
                chunking_strategy=chunking_strategy,
                page_numbers=None,
                section_filter=None,
                collection_name=collection_name,
            )

        if mode == RetrievalMode.FILTERED_SEMANTIC:
            return self._semantic_retrieve(
                query=cleaned_query,
                top_k=top_k,
                document_ids=document_ids,
                chunking_strategy=chunking_strategy,
                page_numbers=page_numbers,
                section_filter=section_filter,
                collection_name=collection_name,
            )

        if mode == RetrievalMode.HYBRID:
            return self._hybrid_retrieve(
                query=cleaned_query,
                top_k=top_k,
                document_ids=document_ids,
                chunking_strategy=chunking_strategy,
                page_numbers=page_numbers,
                section_filter=section_filter,
                collection_name=collection_name,
                rrf_k=rrf_k,
                semantic_weight=semantic_weight,
                keyword_weight=keyword_weight,
            )

        raise ValidationDomainError(f"Unsupported retrieval mode: {mode}")

    def _semantic_retrieve(
        self,
        query: str,
        top_k: int,
        document_ids: Optional[List[str]],
        chunking_strategy: Optional[ChunkingStrategy],
        page_numbers: Optional[List[int]],
        section_filter: Optional[str],
        collection_name: Optional[str],
    ) -> List[RetrievedChunk]:
        """Execute dense cosine similarity retrieval with optional metadata filters."""
        query_vector = self.embedder.embed_query(query)
        fetch_k = top_k * 5 if section_filter else top_k
        candidates = self.vector_store.similarity_search(
            query_embedding=query_vector,
            top_k=fetch_k,
            document_ids=document_ids,
            chunking_strategy=chunking_strategy,
            page_numbers=page_numbers,
            collection_name=collection_name,
        )
        if section_filter:
            needle = section_filter.strip().lower()
            candidates = [
                item
                for item in candidates
                if needle in item.chunk.section_heading.lower()
            ]
        return candidates[:top_k]

    def _hybrid_retrieve(
        self,
        query: str,
        top_k: int,
        document_ids: Optional[List[str]],
        chunking_strategy: Optional[ChunkingStrategy],
        page_numbers: Optional[List[int]],
        section_filter: Optional[str],
        collection_name: Optional[str],
        rrf_k: int,
        semantic_weight: float,
        keyword_weight: float,
    ) -> List[RetrievedChunk]:
        """Combine semantic vector ranking and Okapi BM25 ranking via Reciprocal Rank Fusion."""
        corpus_chunks = self.vector_store.list_chunks(
            document_ids=document_ids,
            chunking_strategy=chunking_strategy,
            page_numbers=page_numbers,
            collection_name=collection_name,
        )
        if section_filter:
            needle = section_filter.strip().lower()
            corpus_chunks = [
                c for c in corpus_chunks if needle in c.section_heading.lower()
            ]
        if not corpus_chunks:
            return []

        # Semantic ranking across full matching candidate pool
        query_vector = self.embedder.embed_query(query)
        sem_results = self.vector_store.similarity_search(
            query_embedding=query_vector,
            top_k=max(top_k * 5, len(corpus_chunks)),
            document_ids=document_ids,
            chunking_strategy=chunking_strategy,
            page_numbers=page_numbers,
            collection_name=collection_name,
        )
        if section_filter:
            needle = section_filter.strip().lower()
            sem_results = [
                item for item in sem_results if needle in item.chunk.section_heading.lower()
            ]

        sem_ranks: Dict[str, int] = {}
        sem_distances: Dict[str, float] = {}
        chunk_lookup: Dict[str, DocumentChunk] = {c.chunk_id: c for c in corpus_chunks}

        for rank, item in enumerate(sem_results, start=1):
            sem_ranks[item.chunk.chunk_id] = rank
            sem_distances[item.chunk.chunk_id] = item.distance
            chunk_lookup[item.chunk.chunk_id] = item.chunk

        # BM25 lexical ranking
        bm25_map = _bm25_scores(query=query, chunks=corpus_chunks)
        nonzero_bm25 = sorted(
            [(cid, score) for cid, score in bm25_map.items() if score > 0.0],
            key=lambda pair: pair[1],
            reverse=True,
        )
        lex_ranks: Dict[str, int] = {
            cid: rank for rank, (cid, _) in enumerate(nonzero_bm25, start=1)
        }

        # Reciprocal Rank Fusion
        max_possible_rrf = (semantic_weight + keyword_weight) / (rrf_k + 1)
        fused: List[RetrievedChunk] = []

        for cid, chunk in chunk_lookup.items():
            rrf_score = 0.0
            if cid in sem_ranks:
                rrf_score += semantic_weight / (rrf_k + sem_ranks[cid])
            if cid in lex_ranks:
                rrf_score += keyword_weight / (rrf_k + lex_ranks[cid])

            if rrf_score == 0.0:
                continue

            normalized_score = min(1.0, max(0.0, rrf_score / max(1e-9, max_possible_rrf)))
            fused.append(
                RetrievedChunk(
                    chunk=chunk,
                    similarity_score=round(normalized_score, 6),
                    distance=round(sem_distances.get(cid, 1.0), 6),
                )
            )

        fused.sort(key=lambda item: item.similarity_score, reverse=True)
        return fused[:top_k]
