"""CLI runner comparing semantic, filtered semantic, and BM25+RRF hybrid retrieval."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.logging import configure_logging
from app.models.document import ChunkingStrategy
from app.services.evaluator import EvaluationService


def main() -> None:
    """Execute the 20-question retrieval mode comparison and print summary metrics."""
    configure_logging(debug=False)
    results = EvaluationService().run_retrieval_comparison(
        strategy=ChunkingStrategy.SECTION_AWARE,
        top_k=5,
    )
    print("\n=== PolicyPilot Retrieval Mode Comparison ===")
    for row in results["modes"]:
        print(
            f"{row['retrieval_mode']:20s} | "
            f"Recall@3={row['recall_at_3']:.4f} ({row['hits_at_3']}/17) | "
            f"Recall@5={row['recall_at_5']:.4f} ({row['hits_at_5']}/17) | "
            f"MRR={row['mrr']:.4f}"
        )


if __name__ == "__main__":
    main()
