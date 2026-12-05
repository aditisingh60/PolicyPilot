"""Document chunking service implementing three independent strategies with strict metadata."""

from dataclasses import dataclass
from typing import List, Optional

from app.core.config import Settings, get_settings
from app.core.exceptions import ValidationDomainError
from app.models.document import (
    ChunkingStrategy,
    DocumentChunk,
    ExtractedPage,
    ExtractedParagraph,
)
from app.utils.text_utils import estimate_tokens, normalize_whitespace, split_sentences


@dataclass(frozen=True)
class _IndexedParagraph:
    """Internal flat representation of an extracted paragraph with provenance."""

    document_id: str
    document_name: str
    page_number: int
    section_heading: str
    paragraph_number: int
    text: str
    tokens: int


@dataclass(frozen=True)
class _IndexedSentence:
    """Internal flat representation of a single sentence with provenance."""

    document_id: str
    document_name: str
    page_number: int
    section_heading: str
    paragraph_number: int
    text: str


class ChunkerService:
    """Splits extracted policy pages into metadata-preserving chunks using three strategies."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def chunk_pages(
        self,
        pages: List[ExtractedPage],
        strategy: ChunkingStrategy = ChunkingStrategy.SECTION_AWARE,
        target_tokens: int = 500,
        overlap_tokens: int = 75,
        window_size: int = 3,
        context_sentences: int = 1,
        stride: int = 2,
        max_section_tokens: int = 600,
    ) -> List[DocumentChunk]:
        """Dispatch page extraction output to the requested chunking strategy."""
        if not pages:
            return []

        if strategy == ChunkingStrategy.FIXED_SIZE:
            return self.chunk_fixed_size(
                pages=pages,
                target_tokens=target_tokens,
                overlap_tokens=overlap_tokens,
            )
        if strategy == ChunkingStrategy.SENTENCE_WINDOW:
            return self.chunk_sentence_window(
                pages=pages,
                window_size=window_size,
                context_sentences=context_sentences,
                stride=stride,
            )
        if strategy == ChunkingStrategy.SECTION_AWARE:
            return self.chunk_section_aware(
                pages=pages,
                max_section_tokens=max_section_tokens,
                overlap_tokens=overlap_tokens,
            )
        raise ValidationDomainError(
            f"Unsupported chunking strategy: {strategy}",
            details={"strategy": str(strategy)},
        )

    def chunk_fixed_size(
        self,
        pages: List[ExtractedPage],
        target_tokens: int = 500,
        overlap_tokens: int = 75,
    ) -> List[DocumentChunk]:
        """Strategy A: Fixed-size (~500 tokens) chunking with overlap and paragraph preference."""
        if target_tokens < 50:
            raise ValidationDomainError("target_tokens must be at least 50.")
        if overlap_tokens < 0 or overlap_tokens >= target_tokens:
            raise ValidationDomainError(
                "overlap_tokens must be non-negative and smaller than target_tokens."
            )

        units = self._flatten_paragraphs(pages)
        if not units:
            return []

        # Break any single oversized paragraph into sentence-aligned pieces first
        atomic_units: List[_IndexedParagraph] = []
        for unit in units:
            if unit.tokens <= target_tokens:
                atomic_units.append(unit)
            else:
                atomic_units.extend(
                    self._split_oversized_paragraph(
                        unit=unit,
                        max_tokens=target_tokens,
                        overlap_tokens=overlap_tokens,
                    )
                )

        chunks: List[DocumentChunk] = []
        buffer: List[_IndexedParagraph] = []
        buffer_tokens = 0
        chunk_idx = 0

        for unit in atomic_units:
            if buffer and buffer_tokens + unit.tokens > target_tokens:
                chunk_idx += 1
                chunks.append(
                    self._build_chunk_from_units(
                        units=buffer,
                        strategy=ChunkingStrategy.FIXED_SIZE,
                        chunk_idx=chunk_idx,
                    )
                )
                # Carry trailing overlap units up to overlap_tokens
                buffer = self._collect_overlap_units(buffer, overlap_tokens)
                buffer_tokens = sum(u.tokens for u in buffer)

                # If overlap + new unit still exceeds target_tokens, drop overlap so we make progress
                if buffer and buffer_tokens + unit.tokens > target_tokens:
                    buffer = []
                    buffer_tokens = 0

            buffer.append(unit)
            buffer_tokens += unit.tokens

        if buffer:
            chunk_idx += 1
            chunks.append(
                self._build_chunk_from_units(
                    units=buffer,
                    strategy=ChunkingStrategy.FIXED_SIZE,
                    chunk_idx=chunk_idx,
                )
            )

        return chunks

    def chunk_sentence_window(
        self,
        pages: List[ExtractedPage],
        window_size: int = 3,
        context_sentences: int = 1,
        stride: int = 2,
    ) -> List[DocumentChunk]:
        """Strategy B: Sentence-window chunking preserving surrounding sentence context."""
        if window_size < 1 or stride < 1 or context_sentences < 0:
            raise ValidationDomainError(
                "window_size and stride must be >= 1, and context_sentences >= 0."
            )

        sentences = self._flatten_sentences(pages)
        if not sentences:
            return []

        chunks: List[DocumentChunk] = []
        total = len(sentences)
        chunk_idx = 0
        start = 0

        while start < total:
            core_end = min(total, start + window_size)
            anchor = sentences[start]

            # Expand context before & after within the same section to prevent topic bleed
            ctx_start = max(0, start - context_sentences)
            while ctx_start < start and sentences[ctx_start].section_heading != anchor.section_heading:
                ctx_start += 1

            ctx_end = min(total, core_end + context_sentences)
            anchor_end_section = sentences[core_end - 1].section_heading
            while ctx_end > core_end and sentences[ctx_end - 1].section_heading != anchor_end_section:
                ctx_end -= 1

            window_slice = sentences[ctx_start:ctx_end]
            combined_text = normalize_whitespace(" ".join(s.text for s in window_slice))
            core_text = normalize_whitespace(" ".join(s.text for s in sentences[start:core_end]))

            if combined_text:
                chunk_idx += 1
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{anchor.document_id}__sentence_window__{chunk_idx:04d}",
                        document_id=anchor.document_id,
                        document_name=anchor.document_name,
                        page_number=anchor.page_number,
                        section_heading=anchor.section_heading,
                        paragraph_number=anchor.paragraph_number,
                        chunking_strategy=ChunkingStrategy.SENTENCE_WINDOW,
                        original_text=combined_text,
                        text=f"[{anchor.section_heading}] {combined_text}"
                        if core_text
                        else combined_text,
                        token_estimate=max(1, estimate_tokens(combined_text)),
                    )
                )

            if core_end >= total:
                break
            start += stride

        return chunks

    def chunk_section_aware(
        self,
        pages: List[ExtractedPage],
        max_section_tokens: int = 600,
        overlap_tokens: int = 75,
    ) -> List[DocumentChunk]:
        """Strategy C: Section-header-aware chunking with secondary splitting for large sections."""
        if max_section_tokens < 100:
            raise ValidationDomainError("max_section_tokens must be at least 100.")

        units = self._flatten_paragraphs(pages)
        if not units:
            return []

        # Group contiguous paragraphs sharing the same section heading
        section_groups: List[List[_IndexedParagraph]] = []
        current_group: List[_IndexedParagraph] = []
        current_heading: Optional[str] = None

        for unit in units:
            if current_heading is None or unit.section_heading == current_heading:
                current_group.append(unit)
                current_heading = unit.section_heading
            else:
                section_groups.append(current_group)
                current_group = [unit]
                current_heading = unit.section_heading

        if current_group:
            section_groups.append(current_group)

        chunks: List[DocumentChunk] = []
        chunk_idx = 0

        for group in section_groups:
            group_tokens = sum(u.tokens for u in group)
            if group_tokens <= max_section_tokens:
                chunk_idx += 1
                chunks.append(
                    self._build_chunk_from_units(
                        units=group,
                        strategy=ChunkingStrategy.SECTION_AWARE,
                        chunk_idx=chunk_idx,
                        prepend_heading=True,
                    )
                )
            else:
                # Secondary splitting strategy inside oversized section:
                # preserve paragraph/clause integrity first, then sentence-split if needed.
                sub_units: List[_IndexedParagraph] = []
                for unit in group:
                    if unit.tokens <= max_section_tokens:
                        sub_units.append(unit)
                    else:
                        sub_units.extend(
                            self._split_oversized_paragraph(
                                unit=unit,
                                max_tokens=max_section_tokens,
                                overlap_tokens=overlap_tokens,
                            )
                        )

                sub_buffer: List[_IndexedParagraph] = []
                sub_tokens = 0
                for sub in sub_units:
                    if sub_buffer and sub_tokens + sub.tokens > max_section_tokens:
                        chunk_idx += 1
                        chunks.append(
                            self._build_chunk_from_units(
                                units=sub_buffer,
                                strategy=ChunkingStrategy.SECTION_AWARE,
                                chunk_idx=chunk_idx,
                                prepend_heading=True,
                            )
                        )
                        sub_buffer = self._collect_overlap_units(sub_buffer, overlap_tokens)
                        sub_tokens = sum(u.tokens for u in sub_buffer)
                        if sub_buffer and sub_tokens + sub.tokens > max_section_tokens:
                            sub_buffer = []
                            sub_tokens = 0

                    sub_buffer.append(sub)
                    sub_tokens += sub.tokens

                if sub_buffer:
                    chunk_idx += 1
                    chunks.append(
                        self._build_chunk_from_units(
                            units=sub_buffer,
                            strategy=ChunkingStrategy.SECTION_AWARE,
                            chunk_idx=chunk_idx,
                            prepend_heading=True,
                        )
                    )

        return chunks

    @staticmethod
    def _flatten_paragraphs(pages: List[ExtractedPage]) -> List[_IndexedParagraph]:
        """Convert non-empty ExtractedPage objects into flat _IndexedParagraph records."""
        flat: List[_IndexedParagraph] = []
        for page in pages:
            if page.is_empty:
                continue
            if page.paragraphs:
                for para in page.paragraphs:
                    cleaned = normalize_whitespace(para.text)
                    if not cleaned:
                        continue
                    flat.append(
                        _IndexedParagraph(
                            document_id=page.document_id,
                            document_name=page.document_name,
                            page_number=page.page_number,
                            section_heading=para.section_heading or page.section_heading,
                            paragraph_number=para.paragraph_number,
                            text=cleaned,
                            tokens=max(1, estimate_tokens(cleaned)),
                        )
                    )
            elif page.raw_text.strip():
                cleaned = normalize_whitespace(page.raw_text)
                flat.append(
                    _IndexedParagraph(
                        document_id=page.document_id,
                        document_name=page.document_name,
                        page_number=page.page_number,
                        section_heading=page.section_heading,
                        paragraph_number=1,
                        text=cleaned,
                        tokens=max(1, estimate_tokens(cleaned)),
                    )
                )
        return flat

    def _flatten_sentences(self, pages: List[ExtractedPage]) -> List[_IndexedSentence]:
        """Segment all extracted paragraphs into provenance-tracked sentences."""
        flat_sentences: List[_IndexedSentence] = []
        for unit in self._flatten_paragraphs(pages):
            sents = split_sentences(unit.text)
            if not sents:
                sents = [unit.text]
            for sent in sents:
                flat_sentences.append(
                    _IndexedSentence(
                        document_id=unit.document_id,
                        document_name=unit.document_name,
                        page_number=unit.page_number,
                        section_heading=unit.section_heading,
                        paragraph_number=unit.paragraph_number,
                        text=sent,
                    )
                )
        return flat_sentences

    @staticmethod
    def _split_oversized_paragraph(
        unit: _IndexedParagraph,
        max_tokens: int,
        overlap_tokens: int,
    ) -> List[_IndexedParagraph]:
        """Split a single paragraph exceeding max_tokens along sentence boundaries."""
        sentences = split_sentences(unit.text)
        if len(sentences) <= 1:
            # Hard word-level fallback if a monolithic string lacks punctuation
            words = unit.text.split()
            word_cap = max(25, int(max_tokens / 1.33))
            word_overlap = min(word_cap // 3, int(overlap_tokens / 1.33))
            step = max(1, word_cap - word_overlap)
            out: List[_IndexedParagraph] = []
            for idx in range(0, len(words), step):
                piece = " ".join(words[idx : idx + word_cap]).strip()
                if piece:
                    out.append(
                        _IndexedParagraph(
                            document_id=unit.document_id,
                            document_name=unit.document_name,
                            page_number=unit.page_number,
                            section_heading=unit.section_heading,
                            paragraph_number=unit.paragraph_number,
                            text=piece,
                            tokens=max(1, estimate_tokens(piece)),
                        )
                    )
                if idx + word_cap >= len(words):
                    break
            return out

        parts: List[_IndexedParagraph] = []
        buf: List[str] = []
        buf_tokens = 0
        for sent in sentences:
            sent_tokens = max(1, estimate_tokens(sent))
            if buf and buf_tokens + sent_tokens > max_tokens:
                joined = " ".join(buf)
                parts.append(
                    _IndexedParagraph(
                        document_id=unit.document_id,
                        document_name=unit.document_name,
                        page_number=unit.page_number,
                        section_heading=unit.section_heading,
                        paragraph_number=unit.paragraph_number,
                        text=joined,
                        tokens=max(1, estimate_tokens(joined)),
                    )
                )
                # Sentence overlap up to overlap_tokens
                overlap_buf: List[str] = []
                overlap_count = 0
                for prev_sent in reversed(buf):
                    pt = max(1, estimate_tokens(prev_sent))
                    if overlap_count + pt > overlap_tokens:
                        break
                    overlap_buf.insert(0, prev_sent)
                    overlap_count += pt
                buf = overlap_buf
                buf_tokens = overlap_count
            buf.append(sent)
            buf_tokens += sent_tokens

        if buf:
            joined = " ".join(buf)
            parts.append(
                _IndexedParagraph(
                    document_id=unit.document_id,
                    document_name=unit.document_name,
                    page_number=unit.page_number,
                    section_heading=unit.section_heading,
                    paragraph_number=unit.paragraph_number,
                    text=joined,
                    tokens=max(1, estimate_tokens(joined)),
                )
            )
        return parts

    @staticmethod
    def _collect_overlap_units(
        units: List[_IndexedParagraph], overlap_tokens: int
    ) -> List[_IndexedParagraph]:
        """Collect trailing paragraphs up to overlap_tokens for boundary continuity."""
        if overlap_tokens <= 0 or not units:
            return []
        overlap: List[_IndexedParagraph] = []
        accumulated = 0
        for unit in reversed(units):
            if accumulated + unit.tokens > overlap_tokens:
                # If the single last paragraph is moderately larger than overlap_tokens,
                # take trailing sentences from it instead of dropping overlap completely.
                if not overlap:
                    sents = split_sentences(unit.text)
                    tail: List[str] = []
                    tail_tokens = 0
                    for sent in reversed(sents):
                        st = max(1, estimate_tokens(sent))
                        if tail_tokens + st > overlap_tokens:
                            break
                        tail.insert(0, sent)
                        tail_tokens += st
                    if tail:
                        tail_text = " ".join(tail)
                        overlap.append(
                            _IndexedParagraph(
                                document_id=unit.document_id,
                                document_name=unit.document_name,
                                page_number=unit.page_number,
                                section_heading=unit.section_heading,
                                paragraph_number=unit.paragraph_number,
                                text=tail_text,
                                tokens=max(1, estimate_tokens(tail_text)),
                            )
                        )
                break
            overlap.insert(0, unit)
            accumulated += unit.tokens
        return overlap

    @staticmethod
    def _build_chunk_from_units(
        units: List[_IndexedParagraph],
        strategy: ChunkingStrategy,
        chunk_idx: int,
        prepend_heading: bool = False,
    ) -> DocumentChunk:
        """Assemble a DocumentChunk preserving exact provenance from its primary unit."""
        anchor = units[0]
        original_text = "\n\n".join(u.text for u in units).strip()
        embed_text = (
            f"[{anchor.section_heading}]\n{original_text}"
            if prepend_heading
            else original_text
        )
        return DocumentChunk(
            chunk_id=f"{anchor.document_id}__{strategy.value}__{chunk_idx:04d}",
            document_id=anchor.document_id,
            document_name=anchor.document_name,
            page_number=anchor.page_number,
            section_heading=anchor.section_heading,
            paragraph_number=anchor.paragraph_number,
            chunking_strategy=strategy,
            original_text=original_text,
            text=embed_text,
            token_estimate=max(1, estimate_tokens(original_text)),
        )
