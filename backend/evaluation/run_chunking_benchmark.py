"""CLI entrypoint to execute the 20-question PolicyPilot chunking benchmark."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.logging import configure_logging
from app.services.evaluator import EvaluationService


def main() -> None:
    """Run all three chunking strategies and emit JSON, CSV, and Markdown reports."""
    configure_logging(debug=False)
    service = EvaluationService()
    results = service.run_chunking_benchmark(top_k=5)
    print("\n=== PolicyPilot Chunking Benchmark Summary ===")
    for row in results["strategies"]:
        print(
            f"{row['chunking_strategy']:16s} | "
            f"Recall@3={row['recall_at_3']:.4f} | "
            f"Recall@5={row['recall_at_5']:.4f} | "
            f"MRR={row['mrr']:.4f} | "
            f"Chunks={row['chunk_count_per_document']:4d} | "
            f"AvgTokens={row['avg_chunk_size_tokens']:.1f}"
        )


if __name__ == "__main__":
    main()
