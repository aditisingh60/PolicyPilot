"""Health check endpoint reporting system and pipeline module readiness."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.models.common import HealthResponse, ModuleStatus
from app.services.evaluator import EvaluationService

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check backend health and pipeline module readiness",
)
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health, environment configuration flags, and module readiness."""
    dataset_loaded = False
    question_count = 0
    try:
        dataset = EvaluationService(settings).load_dataset()
        dataset_loaded = True
        question_count = len(dataset.questions)
    except Exception:
        dataset_loaded = False
        question_count = 0

    modules: List[ModuleStatus] = [
        ModuleStatus(
            name="pdf_extractor",
            status="ready",
            description="PyMuPDF page, heading, paragraph, and scanned-PDF extraction",
        ),
        ModuleStatus(
            name="chunker",
            status="ready",
            description="Fixed-size, sentence-window, and section-aware chunking",
        ),
        ModuleStatus(
            name="embedder",
            status="ready",
            description=f"Sentence Transformers ({settings.embedding_model_name})",
        ),
        ModuleStatus(
            name="vector_store",
            status="ready",
            description=f"ChromaDB persistent collection ({settings.chroma_collection_name})",
        ),
        ModuleStatus(
            name="retriever",
            status="ready",
            description="Semantic, metadata-filtered, and BM25+RRF hybrid retrieval",
        ),
        ModuleStatus(
            name="answer_generator",
            status="ready" if settings.is_gemini_configured else "misconfigured",
            description=f"Gemini API ({settings.gemini_model}) strictly grounded generator",
        ),
        ModuleStatus(
            name="citation_manager",
            status="ready",
            description="Chunk-grounded page, section, and paragraph citation validator",
        ),
        ModuleStatus(
            name="evaluator",
            status="ready" if dataset_loaded else "misconfigured",
            description="20-question verified policy QA benchmark & chunking evaluator",
        ),
    ]

    overall_status = "ok" if dataset_loaded else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        stage="stage_3_rag_pipeline",
        timestamp=datetime.now(timezone.utc),
        gemini_configured=settings.is_gemini_configured,
        evaluation_dataset_loaded=dataset_loaded,
        evaluation_question_count=question_count,
        modules=modules,
    )
