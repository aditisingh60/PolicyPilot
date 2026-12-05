"""Evaluation dataset and RAG benchmark Pydantic models."""

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class QuestionType(str, Enum):
    """Categorization of evaluation questions for systematic RAG testing."""

    DIRECT_FACTUAL = "direct_factual"
    MULTI_PARAGRAPH = "multi_paragraph"
    CONDITIONAL_EXCEPTION = "conditional_exception"
    NUMERICAL = "numerical"
    UNANSWERABLE = "unanswerable"


class EvaluationQuestion(BaseModel):
    """Single verified ground-truth item in backend/evaluation/questions.json."""

    question_id: str = Field(..., description="Unique question identifier (e.g., Q01).")
    question: str = Field(..., description="Natural-language policy question.")
    expected_answer: str = Field(
        ..., description="Verified expected answer strictly grounded in the PDF."
    )
    expected_source_page: Optional[int] = Field(
        default=None,
        ge=1,
        description="1-indexed PDF page number containing the answer (null if unanswerable).",
    )
    expected_section: str = Field(
        ..., description="Exact section name/number in the policy PDF (or N/A)."
    )
    relevant_source_paragraph: str = Field(
        ...,
        description="Verbatim source paragraph(s) from the PDF supporting the answer.",
    )
    question_type: QuestionType = Field(
        ..., description="Category of reasoning required by this question."
    )


class EvaluationDataset(BaseModel):
    """Top-level schema for the policy evaluation benchmark JSON file."""

    dataset_name: str
    document_title: str
    document_filename: str
    source_url: str
    verified_date: str
    total_pages: int = Field(..., ge=1)
    questions: List[EvaluationQuestion] = Field(..., min_length=1)


class EvaluationSummaryResponse(BaseModel):
    """API response summarizing the loaded evaluation dataset."""

    dataset_name: str
    document_title: str
    document_filename: str
    source_url: str
    total_pages: int
    total_questions: int
    breakdown_by_type: Dict[str, int]
    questions: List[EvaluationQuestion]


class EvaluationRunRequest(BaseModel):
    """Request payload for triggering an automated RAG evaluation run (Stage 2)."""

    top_k: int = Field(default=5, ge=1, le=20)
    question_ids: Optional[List[str]] = Field(default=None)


class EvaluationRunResponse(BaseModel):
    """Summary metrics from running the RAG pipeline on the benchmark (Stage 2)."""

    total_evaluated: int
    retrieval_hit_rate: float
    citation_accuracy: float
    abstention_accuracy: float
