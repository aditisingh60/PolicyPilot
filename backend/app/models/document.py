"""Document ingestion, extraction, chunking, and retrieval Pydantic models."""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field


class ChunkingStrategy(str, Enum):
    """Supported document chunking strategies for PolicyPilot."""

    FIXED_SIZE = "fixed_size"
    SENTENCE_WINDOW = "sentence_window"
    SECTION_AWARE = "section_aware"


class DocumentMetadata(BaseModel):
    """Metadata describing an uploaded or reference policy PDF."""

    document_id: str = Field(..., description="Unique identifier for the document.")
    document_name: str = Field(..., description="Original PDF document filename.")
    filename: str = Field(..., description="Alias of document_name for API clients.")
    title: Optional[str] = Field(default=None, description="Detected document title.")
    source_url: Optional[str] = Field(
        default=None, description="Official public URL if applicable."
    )
    total_pages: Optional[int] = Field(
        default=None, ge=1, description="Total number of pages in the PDF."
    )
    page_count: Optional[int] = Field(
        default=None, ge=1, description="Alias of total_pages."
    )
    file_size_bytes: int = Field(..., ge=0, description="File size in bytes.")
    status: Literal[
        "reference", "uploaded", "processing", "indexed", "ocr_required", "failed"
    ] = Field(..., description="Current processing state.")
    chunk_count: int = Field(
        default=0, ge=0, description="Number of chunks stored in ChromaDB."
    )
    chunking_strategy: Optional[ChunkingStrategy] = Field(
        default=None, description="Chunking strategy used when indexing."
    )
    content_hash: Optional[str] = Field(
        default=None, description="SHA-256 digest of the PDF bytes for deduplication."
    )
    uploaded_at: Optional[datetime] = Field(
        default=None, description="UTC timestamp when the document was registered."
    )


class ExtractedParagraph(BaseModel):
    """Represents a single paragraph extracted from a policy PDF page."""

    paragraph_number: int = Field(
        ..., ge=1, description="1-indexed paragraph position within the page."
    )
    section_heading: str = Field(
        ..., description="Active section heading governing this paragraph."
    )
    text: str = Field(..., min_length=1, description="Cleaned paragraph text.")
    is_heading: bool = Field(
        default=False, description="True if this block is itself a section heading."
    )


class ExtractedPage(BaseModel):
    """Represents text and structural blocks extracted from a single PDF page."""

    document_id: str
    document_name: str
    page_number: int = Field(..., ge=1, description="1-indexed page number.")
    section_heading: str = Field(
        default="Document Start",
        description="Primary or active section heading on this page.",
    )
    headings: List[str] = Field(
        default_factory=list, description="Headings detected directly on this page."
    )
    paragraphs: List[ExtractedParagraph] = Field(
        default_factory=list, description="Ordered paragraphs extracted from the page."
    )
    raw_text: str = Field(default="", description="Full extracted text of the page.")
    is_empty: bool = Field(
        default=False, description="True if page contains no meaningful selectable text."
    )
    image_count: int = Field(
        default=0, ge=0, description="Number of embedded raster images on the page."
    )
    char_count: int = Field(
        default=0, ge=0, description="Alphanumeric character count on the page."
    )


class DocumentExtractionResult(BaseModel):
    """Complete page-by-page extraction output for a policy PDF."""

    document_id: str
    document_name: str
    title: Optional[str] = None
    total_pages: int = Field(..., ge=1)
    empty_pages: List[int] = Field(default_factory=list)
    is_scanned: bool = Field(default=False)
    pages: List[ExtractedPage] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    """Represents a chunk with mandatory citation metadata for embedding and storage."""

    chunk_id: str = Field(..., description="Deterministic unique chunk identifier.")
    document_id: str = Field(..., description="Parent document ID.")
    document_name: str = Field(..., description="Parent PDF filename.")
    page_number: int = Field(..., ge=1, description="1-indexed source PDF page.")
    section_heading: str = Field(
        ..., description="Section heading associated with this chunk."
    )
    paragraph_number: int = Field(
        ..., ge=1, description="1-indexed starting paragraph number on the page."
    )
    chunking_strategy: ChunkingStrategy = Field(
        ..., description="Strategy that produced this chunk."
    )
    original_text: str = Field(
        ..., min_length=1, description="Verbatim source passage text for citations."
    )
    text: str = Field(
        ...,
        min_length=1,
        description="Text representation embedded into the vector index.",
    )
    token_estimate: int = Field(
        ..., ge=1, description="Estimated token count of the chunk."
    )

    def to_chroma_metadata(self) -> Dict[str, Union[str, int, float, bool]]:
        """Serialize mandatory citation metadata into ChromaDB-compatible flat primitives."""
        return {
            "document_id": self.document_id,
            "document_name": self.document_name,
            "chunk_id": self.chunk_id,
            "page_number": int(self.page_number),
            "section_heading": self.section_heading,
            "paragraph_number": int(self.paragraph_number),
            "chunking_strategy": self.chunking_strategy.value,
            "original_text": self.original_text,
            "token_estimate": int(self.token_estimate),
        }


class RetrievedChunk(BaseModel):
    """Chunk returned from vector similarity search with relevance score."""

    chunk: DocumentChunk
    similarity_score: float = Field(..., description="Normalized similarity score.")
    distance: float = Field(..., description="Raw vector distance from ChromaDB.")


class DocumentUploadResponse(BaseModel):
    """Response returned after uploading, extracting, chunking, and indexing a PDF."""

    document: DocumentMetadata
    chunk_count: int = Field(..., ge=0)
    empty_pages: List[int] = Field(default_factory=list)
    message: str


class DocumentListResponse(BaseModel):
    """Response listing policy PDFs available in the workspace."""

    documents: List[DocumentMetadata] = Field(default_factory=list)
    total: int = Field(..., ge=0)


class DocumentDeleteResponse(BaseModel):
    """Response returned after deleting a document and its vectors."""

    document_id: str
    deleted_vectors: int = Field(..., ge=0)
    deleted_file: bool
    message: str
