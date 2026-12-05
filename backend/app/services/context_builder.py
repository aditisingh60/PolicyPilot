"""Context builder assembling deduplicated, boundary-preserved, metadata-rich prompts."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

from app.core.config import Settings, get_settings
from app.models.document import RetrievedChunk
from app.utils.text_utils import estimate_tokens, normalize_whitespace


@dataclass(frozen=True)
class ContextBuildResult:
    """Output produced by ContextBuilderService."""

    context_text: str
    included_chunks: List[RetrievedChunk]
    dropped_count: int
    duplicate_count: int
    total_tokens: int
    document_count: int


class ContextBuilderService:
    """Constructs token-bounded LLM context while preserving boundaries and full citations."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def build_context(
        self,
        retrieved_chunks: List[RetrievedChunk],
        max_context_tokens: int | None = None,
    ) -> ContextBuildResult:
        """Deduplicate, preserve document boundaries, attach metadata, and stay within budget."""
        budget = max_context_tokens or self.settings.max_context_tokens
        if not retrieved_chunks:
            return ContextBuildResult(
                context_text="",
                included_chunks=[],
                dropped_count=0,
                duplicate_count=0,
                total_tokens=0,
                document_count=0,
            )

        # 1. Deduplicate by chunk_id and exact content/location fingerprint
        deduped: List[RetrievedChunk] = []
        seen_ids: Set[str] = set()
        seen_fingerprints: Set[Tuple[str, int, int, str]] = set()
        duplicate_count = 0

        for item in retrieved_chunks:
            chunk = item.chunk
            fingerprint = (
                chunk.document_id,
                chunk.page_number,
                chunk.paragraph_number,
                normalize_whitespace(chunk.original_text).lower(),
            )
            if chunk.chunk_id in seen_ids or fingerprint in seen_fingerprints:
                duplicate_count += 1
                continue
            seen_ids.add(chunk.chunk_id)
            seen_fingerprints.add(fingerprint)
            deduped.append(item)

        # 2. Select highest-relevance passages within token budget without stripping metadata
        selected: List[RetrievedChunk] = []
        dropped_count = 0
        running_tokens = 0
        overhead_per_doc = 24  # Reserved tokens for document boundary headers

        doc_ids_seen: Set[str] = set()
        for item in deduped:
            passage_block = self._format_passage_block(item, index=len(selected) + 1)
            passage_tokens = estimate_tokens(passage_block)
            extra_doc_tokens = (
                overhead_per_doc if item.chunk.document_id not in doc_ids_seen else 0
            )

            if selected and (running_tokens + passage_tokens + extra_doc_tokens > budget):
                dropped_count += 1
                continue

            selected.append(item)
            doc_ids_seen.add(item.chunk.document_id)
            running_tokens += passage_tokens + extra_doc_tokens

        # 3. Group selected passages by document boundary and order coherently by page/paragraph
        doc_order: List[str] = []
        grouped: Dict[str, List[RetrievedChunk]] = defaultdict(list)
        for item in selected:
            doc_id = item.chunk.document_id
            if doc_id not in grouped:
                doc_order.append(doc_id)
            grouped[doc_id].append(item)

        doc_sections: List[str] = []
        passage_counter = 0
        for doc_id in doc_order:
            doc_chunks = sorted(
                grouped[doc_id],
                key=lambda rc: (rc.chunk.page_number, rc.chunk.paragraph_number, rc.chunk.chunk_id),
            )
            doc_name = doc_chunks[0].chunk.document_name
            lines = [f"=== DOCUMENT START: {doc_name} (document_id: {doc_id}) ==="]
            for rc in doc_chunks:
                passage_counter += 1
                lines.append(self._format_passage_block(rc, index=passage_counter))
            lines.append(f"=== DOCUMENT END: {doc_name} ===")
            doc_sections.append("\n\n".join(lines))

        context_text = "\n\n".join(doc_sections)
        total_tokens = estimate_tokens(context_text)

        return ContextBuildResult(
            context_text=context_text,
            included_chunks=selected,
            dropped_count=dropped_count,
            duplicate_count=duplicate_count,
            total_tokens=total_tokens,
            document_count=len(doc_order),
        )

    @staticmethod
    def _format_passage_block(item: RetrievedChunk, index: int) -> str:
        """Render a single passage with mandatory citation provenance metadata."""
        c = item.chunk
        return (
            f"[PASSAGE {index}]\n"
            f"chunk_id: {c.chunk_id}\n"
            f"document_name: {c.document_name}\n"
            f"page_number: {c.page_number}\n"
            f"section_heading: {c.section_heading}\n"
            f"paragraph_number: {c.paragraph_number}\n"
            f"source_text:\n{c.original_text}"
        )
