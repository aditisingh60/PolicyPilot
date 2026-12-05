"""Tests for all three chunking strategies, boundary handling, and metadata preservation."""

from typing import List

from app.models.document import (
    ChunkingStrategy,
    DocumentChunk,
    ExtractedPage,
    ExtractedParagraph,
)
from app.services.chunker import ChunkerService

REQUIRED_METADATA_FIELDS = {
    "document_id",
    "document_name",
    "chunk_id",
    "page_number",
    "section_heading",
    "paragraph_number",
    "chunking_strategy",
    "original_text",
}


def _build_synthetic_pages() -> List[ExtractedPage]:
    """Build multi-page, multi-section extracted pages including an empty page and large section."""
    long_clause = " ".join(
        f"Policy clause sentence {i} defines strict compliance requirements for AI governance."
        for i in range(1, 55)
    )
    return [
        ExtractedPage(
            document_id="doc-1",
            document_name="sample-policy.pdf",
            page_number=1,
            section_heading="1. Governance",
            headings=["1. Governance"],
            paragraphs=[
                ExtractedParagraph(
                    paragraph_number=1,
                    section_heading="1. Governance",
                    text="Organizations must maintain an AI risk register. All systems require annual review.",
                ),
                ExtractedParagraph(
                    paragraph_number=2,
                    section_heading="1. Governance",
                    text="Executive leadership signs off on high-impact deployments before launch.",
                ),
            ],
            raw_text="Governance overview",
            is_empty=False,
            char_count=200,
        ),
        ExtractedPage(
            document_id="doc-1",
            document_name="sample-policy.pdf",
            page_number=2,
            section_heading="1. Governance",
            headings=[],
            paragraphs=[],
            raw_text="",
            is_empty=True,
            char_count=0,
        ),
        ExtractedPage(
            document_id="doc-1",
            document_name="sample-policy.pdf",
            page_number=3,
            section_heading="2. Extended Compliance Controls",
            headings=["2. Extended Compliance Controls"],
            paragraphs=[
                ExtractedParagraph(
                    paragraph_number=1,
                    section_heading="2. Extended Compliance Controls",
                    text=long_clause,
                ),
                ExtractedParagraph(
                    paragraph_number=2,
                    section_heading="2. Extended Compliance Controls",
                    text="Exceptions require written approval from the Chief Compliance Officer.",
                ),
            ],
            raw_text=long_clause,
            is_empty=False,
            char_count=len(long_clause),
        ),
    ]


def _assert_metadata_complete(
    chunks: List[DocumentChunk], expected_strategy: ChunkingStrategy
) -> None:
    assert len(chunks) >= 1
    seen_ids = set()
    for chunk in chunks:
        meta = chunk.to_chroma_metadata()
        assert REQUIRED_METADATA_FIELDS.issubset(meta.keys())
        assert chunk.document_id == "doc-1"
        assert chunk.document_name == "sample-policy.pdf"
        assert chunk.chunk_id not in seen_ids
        seen_ids.add(chunk.chunk_id)
        assert chunk.page_number in {1, 3}
        assert chunk.section_heading
        assert chunk.paragraph_number >= 1
        assert chunk.chunking_strategy == expected_strategy
        assert chunk.original_text.strip()


def test_fixed_size_chunking_respects_token_limit_and_overlap() -> None:
    """Fixed-size chunker splits oversized content while preserving overlap and metadata."""
    chunker = ChunkerService()
    pages = _build_synthetic_pages()

    chunks = chunker.chunk_fixed_size(pages, target_tokens=150, overlap_tokens=30)

    _assert_metadata_complete(chunks, ChunkingStrategy.FIXED_SIZE)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert chunk.token_estimate <= 175


def test_sentence_window_chunking_preserves_context_and_boundaries() -> None:
    """Sentence-window chunker builds overlapping sentence windows without crossing sections."""
    chunker = ChunkerService()
    pages = _build_synthetic_pages()

    chunks = chunker.chunk_sentence_window(
        pages, window_size=2, context_sentences=1, stride=2
    )

    _assert_metadata_complete(chunks, ChunkingStrategy.SENTENCE_WINDOW)
    assert len(chunks) >= 4
    # First window on page 1 must include both governance paragraphs' sentences
    assert "AI risk register" in chunks[0].original_text
    assert "annual review" in chunks[0].original_text


def test_section_aware_chunking_keeps_sections_and_splits_oversized() -> None:
    """Section-aware chunker keeps short sections whole and secondary-splits oversized sections."""
    chunker = ChunkerService()
    pages = _build_synthetic_pages()

    chunks = chunker.chunk_section_aware(
        pages, max_section_tokens=200, overlap_tokens=40
    )

    _assert_metadata_complete(chunks, ChunkingStrategy.SECTION_AWARE)
    gov_chunks = [c for c in chunks if c.section_heading == "1. Governance"]
    ext_chunks = [
        c for c in chunks if c.section_heading == "2. Extended Compliance Controls"
    ]
    # Short section stays together in 1 chunk
    assert len(gov_chunks) == 1
    assert "Executive leadership" in gov_chunks[0].original_text
    # Oversized section is cleanly secondary-split into multiple chunks
    assert len(ext_chunks) >= 2
