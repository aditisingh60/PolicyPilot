"""Evaluation dataset inspection and real benchmark result endpoints."""

import json
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends

from app.core.config import Settings
from app.core.privacy import workspace
from app.models.document import ChunkingStrategy
from app.models.evaluation import (
    EvaluationRunRequest,
    EvaluationRunResponse,
    EvaluationSummaryResponse,
)
from app.services.evaluator import EvaluationService

router = APIRouter(prefix="/evaluation", tags=["Evaluation"])


def _results_dir(settings: Settings) -> Path:
    return Path(settings.evaluation_dataset_path).parent / "results"


def _read_json_if_exists(path: Path) -> Dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _append_run_history(results_dir: Path, entry: Dict[str, Any]) -> None:
    history_path = results_dir / "evaluation_history.json"
    history: List[Dict[str, Any]] = []
    if history_path.exists():
        try:
            loaded = json.loads(history_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []
    history.insert(0, entry)
    history_path.write_text(json.dumps(history[:20], indent=2), encoding="utf-8")


@router.get(
    "/dataset",
    response_model=EvaluationSummaryResponse,
    summary="Inspect the verified 20-question evaluation dataset",
)
def get_evaluation_dataset(
    settings: Settings = Depends(workspace),
) -> EvaluationSummaryResponse:
    """Load and return the verified evaluation benchmark from questions.json."""
    return EvaluationService(settings).get_summary()


@router.get(
    "/results",
    summary="Return persisted chunking & retrieval benchmark results and run history",
)
def get_evaluation_results(
    settings: Settings = Depends(workspace),
) -> Dict[str, Any]:
    """Read actual saved benchmark outputs from backend/evaluation/results/."""
    rdir = _results_dir(settings)
    chunking = _read_json_if_exists(rdir / "chunking_benchmark_results.json")
    retrieval = _read_json_if_exists(rdir / "retrieval_comparison_results.json")

    history_path = rdir / "evaluation_history.json"
    history: List[Dict[str, Any]] = []
    if history_path.exists():
        try:
            loaded = json.loads(history_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []

    # Seed initial history from existing verified runs on disk if history log is empty
    if not history:
        if chunking:
            history.append(
                {
                    "run_type": "chunking_benchmark",
                    "generated_at_utc": chunking.get("generated_at_utc"),
                    "document_filename": chunking.get("document_filename"),
                    "total_questions": chunking.get("total_questions"),
                    "summary": chunking.get("strategies", []),
                }
            )
        if retrieval:
            history.append(
                {
                    "run_type": "retrieval_comparison",
                    "generated_at_utc": retrieval.get("generated_at_utc"),
                    "document_filename": retrieval.get("document_filename"),
                    "total_questions": len(
                        (retrieval.get("per_question_results") or {}).get("hybrid", [])
                    ),
                    "summary": retrieval.get("modes", []),
                }
            )

    return {
        "chunking_benchmark": chunking,
        "retrieval_comparison": retrieval,
        "history": history,
    }


@router.post(
    "/run-chunking",
    summary="Execute the 20-question chunking benchmark across all three strategies",
)
def run_chunking_benchmark_endpoint(
    top_k: int = 5,
    settings: Settings = Depends(workspace),
) -> Dict[str, Any]:
    """Run all three chunking strategies live and persist results + run history."""
    payload = EvaluationService(settings).run_chunking_benchmark(top_k=top_k)
    _append_run_history(
        _results_dir(settings),
        {
            "run_type": "chunking_benchmark",
            "generated_at_utc": payload.get("generated_at_utc"),
            "document_filename": payload.get("document_filename"),
            "total_questions": payload.get("total_questions"),
            "summary": payload.get("strategies", []),
        },
    )
    return payload


@router.post(
    "/run-retrieval",
    summary="Execute the 20-question retrieval mode comparison live",
)
def run_retrieval_comparison_endpoint(
    strategy: ChunkingStrategy = ChunkingStrategy.SECTION_AWARE,
    top_k: int = 5,
    settings: Settings = Depends(workspace),
) -> Dict[str, Any]:
    """Compare semantic, filtered_semantic, and hybrid retrieval live."""
    payload = EvaluationService(settings).run_retrieval_comparison(
        strategy=strategy,
        top_k=top_k,
    )
    _append_run_history(
        _results_dir(settings),
        {
            "run_type": "retrieval_comparison",
            "generated_at_utc": payload.get("generated_at_utc"),
            "document_filename": payload.get("document_filename"),
            "total_questions": len(
                (payload.get("per_question_results") or {}).get("hybrid", [])
            ),
            "summary": payload.get("modes", []),
        },
    )
    return payload


@router.post(
    "/run",
    response_model=EvaluationRunResponse,
    summary="Run automated RAG evaluation against the benchmark",
)
def run_evaluation(
    request: EvaluationRunRequest,
    settings: Settings = Depends(workspace),
) -> EvaluationRunResponse:
    """Trigger automated evaluation."""
    return EvaluationService(settings).run_benchmark(request)
