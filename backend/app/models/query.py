"""Question-answering, chat, retrieval mode, and citation Pydantic models."""

from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.document import ChunkingStrategy


class RetrievalMode(str, Enum):
    """Supported retrieval modes for PolicyPilot."""

    SEMANTIC = "semantic"
    FILTERED_SEMANTIC = "filtered_semantic"
    HYBRID = "hybrid"


class Citation(BaseModel):
    """Exact provenance pointer back to the source policy PDF."""

    document_id: Optional[str] = Field(
        default=None, description="Source document identifier."
    )
    document_name: str = Field(..., description="Human-readable policy document name.")
    page_number: int = Field(..., ge=1, description="1-indexed PDF page number.")
    section: str = Field(..., description="Section heading or identifier.")
    paragraph_number: int = Field(
        default=1, ge=1, description="1-indexed paragraph number on the page."
    )
    chunk_id: str = Field(
        default="", description="Source chunk identifier in ChromaDB."
    )
    source_text: str = Field(
        default="",
        description="Original supporting paragraph text from the retrieved chunk.",
    )
    # Backward-compatible aliases from Stage 1
    paragraph: Optional[str] = Field(
        default=None, description="Alias of source_text."
    )
    paragraph_index: Optional[int] = Field(
        default=None, ge=0, description="Zero-based paragraph index on the page."
    )
    relevance_score: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Retrieval similarity/fusion score."
    )

    @model_validator(mode="after")
    def sync_aliases(self) -> "Citation":
        """Keep source_text/paragraph and paragraph_number/paragraph_index synchronized."""
        if not self.source_text and self.paragraph:
            self.source_text = self.paragraph
        elif self.source_text and not self.paragraph:
            self.paragraph = self.source_text
        if self.paragraph_index is None:
            self.paragraph_index = max(0, self.paragraph_number - 1)
        return self


class QueryRequest(BaseModel):
    """Request payload for asking a natural-language policy question."""

    question: str = Field(
        ...,
        min_length=3,
        max_length=1500,
        description="Natural-language question about the uploaded policy documents.",
    )
    document_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional filter restricting retrieval to specific document IDs.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of policy chunks to retrieve.",
    )
    chunking_strategy: ChunkingStrategy = Field(
        default=ChunkingStrategy.SECTION_AWARE,
        description="Chunking strategy index to query.",
    )
    retrieval_mode: RetrievalMode = Field(
        default=RetrievalMode.HYBRID,
        description="Retrieval mode: semantic, filtered_semantic, or hybrid.",
    )
    section_filter: Optional[str] = Field(
        default=None,
        description="Optional section heading substring filter for metadata-filtered search.",
    )
    page_numbers: Optional[List[int]] = Field(
        default=None,
        description="Optional page number filter for metadata-filtered search.",
    )


class ChatRequest(QueryRequest):
    """Request payload for conversational document-scoped RAG chat."""

    session_id: Optional[str] = Field(
        default=None,
        description="Optional conversation session identifier for document-scoped memory.",
    )


class QueryResponse(BaseModel):
    """Grounded answer response with strict provenance citations."""

    question: str
    answer: str
    found_in_documents: bool = Field(
        ...,
        description="True when supported by retrieved policy passages; False if abstaining.",
    )
    grounded: bool = Field(
        ...,
        description="Alias of found_in_documents for backward compatibility.",
    )
    confidence: Literal["high", "medium", "low", "none"] = Field(
        default="high", description="Model/citation-verified confidence level."
    )
    citations: List[Citation] = Field(default_factory=list)
    retrieval_mode: RetrievalMode = RetrievalMode.HYBRID
    chunking_strategy: ChunkingStrategy = ChunkingStrategy.SECTION_AWARE
    model: str
    latency_ms: Optional[float] = Field(default=None, ge=0.0)


class ChatResponse(BaseModel):
    """Structured conversational RAG response matching PolicyPilot's citation contract."""

    answer: str
    citations: List[Citation] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low", "none"]
    found_in_documents: bool
    session_id: str
    question: str
    retrieval_mode: RetrievalMode
    chunking_strategy: ChunkingStrategy
    model: str
    latency_ms: Optional[float] = Field(default=None, ge=0.0)
