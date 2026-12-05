"""Evaluation service module for dataset loading and chunking retrieval benchmarking."""

import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import BACKEND_ROOT, Settings, get_settings
from app.core.exceptions import ResourceNotFoundError, StageNotImplementedError
from app.core.logging import get_logger
from app.models.document import ChunkingStrategy, DocumentChunk, RetrievedChunk
from app.models.evaluation import (
    EvaluationDataset,
    EvaluationQuestion,
    EvaluationRunRequest,
    EvaluationRunResponse,
    EvaluationSummaryResponse,
    QuestionType,
)
from app.models.query import RetrievalMode
from app.services.chunker import ChunkerService
from app.services.embedder import EmbeddingService
from app.services.pdf_extractor import PDFExtractorService
from app.services.retriever import RetrieverService
from app.services.vector_store import VectorStoreService
from app.utils.file_utils import ensure_directory

logger = get_logger("evaluator")


def _norm_eval_text(text: str) -> str:
    """Normalize whitespace, quotes, and dashes for strict source-paragraph matching."""
    cleaned = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("–", "-")
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned


def is_chunk_relevant(chunk: DocumentChunk, question: EvaluationQuestion) -> bool:
    """Judge whether a retrieved chunk contains the verified source paragraph & page.

    Unanswerable questions have no valid ground-truth source passage and always return False.
    """
    if question.question_type == QuestionType.UNANSWERABLE or question.expected_source_page is None:
        return False

    # Allow exact page or immediately preceding page when a multi-paragraph chunk spans a page break
    if abs(chunk.page_number - question.expected_source_page) > 1:
        return False

    chunk_norm = _norm_eval_text(chunk.original_text)
    if not chunk_norm:
        return False

    # Split expected relevant_source_paragraph on "..." or paragraph breaks
    segments = [
        _norm_eval_text(seg)
        for seg in re.split(r"\.\.\.|\n\n+", question.relevant_source_paragraph)
        if seg.strip()
    ]
    if not segments:
        return False

    for seg in segments:
        # 1. Exact containment of a full verified segment (or vice versa for shorter windows)
        if seg in chunk_norm or (len(chunk_norm) >= 80 and chunk_norm in seg):
            return True

        # 2. Substantial contiguous verbatim overlap (>= 65 chars) verified on exact/adjacent page
        matcher = SequenceMatcher(None, seg, chunk_norm)
        longest = matcher.find_longest_match(0, len(seg), 0, len(chunk_norm))
        if longest.size >= 65 and chunk.page_number == question.expected_source_page:
            return True
        if longest.size >= 100 and abs(chunk.page_number - question.expected_source_page) <= 1:
            return True

        # 3. High ordered word overlap on exact expected page (handles minor PDF hyphenation diffs)
        if chunk.page_number == question.expected_source_page:
            seg_words = [w for w in re.findall(r"[a-z0-9]+", seg) if len(w) > 2]
            chunk_words = set(re.findall(r"[a-z0-9]+", chunk_norm))
            if seg_words:
                coverage = sum(1 for w in seg_words if w in chunk_words) / len(seg_words)
                if coverage >= 0.70:
                    return True

    return False


class EvaluationService:
    """Manages the verified evaluation dataset and chunking/RAG benchmarks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def load_dataset(self) -> EvaluationDataset:
        """Load and validate the evaluation dataset JSON against Pydantic schemas."""
        dataset_path = Path(self.settings.evaluation_dataset_path)
        if not dataset_path.exists():
            raise ResourceNotFoundError("EvaluationDataset", str(dataset_path))

        raw_data = json.loads(dataset_path.read_text(encoding="utf-8"))
        return EvaluationDataset.model_validate(raw_data)

    def get_summary(self) -> EvaluationSummaryResponse:
        """Return summary statistics and all questions in the evaluation benchmark."""
        dataset = self.load_dataset()
        counts = Counter(q.question_type.value for q in dataset.questions)
        return EvaluationSummaryResponse(
            dataset_name=dataset.dataset_name,
            document_title=dataset.document_title,
            document_filename=dataset.document_filename,
            source_url=dataset.source_url,
            total_pages=dataset.total_pages,
            total_questions=len(dataset.questions),
            breakdown_by_type=dict(sorted(counts.items())),
            questions=dataset.questions,
        )

    def run_chunking_benchmark(
        self,
        top_k: int = 5,
        output_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Run all three chunking strategies against the 20-question dataset and save reports."""
        dataset = self.load_dataset()
        pdf_path = Path(self.settings.data_directory) / dataset.document_filename
        if not pdf_path.exists():
            pdf_path = BACKEND_ROOT / "data" / dataset.document_filename
        if not pdf_path.exists():
            raise ResourceNotFoundError("PolicyPDF", str(pdf_path))

        results_dir = ensure_directory(
            output_dir or (Path(self.settings.evaluation_dataset_path).parent / "results")
        )
        benchmark_chroma_dir = Path(self.settings.data_directory) / ".benchmark_chroma"

        extractor = PDFExtractorService(self.settings)
        chunker = ChunkerService(self.settings)
        embedder = EmbeddingService(self.settings)
        vector_store = VectorStoreService(
            settings=self.settings,
            persist_directory=str(benchmark_chroma_dir),
        )

        document_id = Path(dataset.document_filename).stem
        extraction = extractor.extract_document(
            pdf_path=pdf_path,
            document_id=document_id,
            document_name=dataset.document_filename,
        )

        # Precompute query embeddings once so all 3 strategies face identical query vectors
        query_vectors = embedder.embed_texts([q.question for q in dataset.questions])

        strategies = [
            ChunkingStrategy.FIXED_SIZE,
            ChunkingStrategy.SENTENCE_WINDOW,
            ChunkingStrategy.SECTION_AWARE,
        ]

        strategy_summaries: List[Dict[str, Any]] = []
        detailed_results: Dict[str, List[Dict[str, Any]]] = {}

        for strategy in strategies:
            collection_name = f"benchmark_{strategy.value}"
            vector_store.reset_collection(collection_name)

            chunks = chunker.chunk_pages(extraction.pages, strategy=strategy)
            embeddings = embedder.embed_texts([c.text for c in chunks])
            vector_store.upsert_chunks(
                chunks=chunks,
                embeddings=embeddings,
                collection_name=collection_name,
            )

            total_chunks = len(chunks)
            avg_chunk_tokens = round(
                sum(c.token_estimate for c in chunks) / max(1, total_chunks), 2
            )
            avg_chunk_chars = round(
                sum(len(c.original_text) for c in chunks) / max(1, total_chunks), 2
            )

            answerable_count = 0
            hits_at_3 = 0
            hits_at_5 = 0
            reciprocal_ranks: List[float] = []
            retrieved_counts: List[int] = []
            per_question_rows: List[Dict[str, Any]] = []

            for q_idx, question in enumerate(dataset.questions):
                retrieved: List[RetrievedChunk] = vector_store.similarity_search(
                    query_embedding=query_vectors[q_idx],
                    top_k=top_k,
                    document_ids=[document_id],
                    chunking_strategy=strategy,
                    collection_name=collection_name,
                )
                retrieved_counts.append(len(retrieved))

                first_relevant_rank: Optional[int] = None
                matched_chunk_id: Optional[str] = None
                for rank, item in enumerate(retrieved, start=1):
                    if is_chunk_relevant(item.chunk, question):
                        first_relevant_rank = rank
                        matched_chunk_id = item.chunk.chunk_id
                        break

                is_answerable = question.question_type != QuestionType.UNANSWERABLE
                if is_answerable:
                    answerable_count += 1
                    if first_relevant_rank is not None:
                        if first_relevant_rank <= 3:
                            hits_at_3 += 1
                        if first_relevant_rank <= 5:
                            hits_at_5 += 1
                        reciprocal_ranks.append(1.0 / first_relevant_rank)
                    else:
                        reciprocal_ranks.append(0.0)

                per_question_rows.append(
                    {
                        "question_id": question.question_id,
                        "question_type": question.question_type.value,
                        "expected_source_page": question.expected_source_page,
                        "retrieved_count": len(retrieved),
                        "first_relevant_rank": first_relevant_rank,
                        "matched_chunk_id": matched_chunk_id,
                        "hit_at_3": bool(first_relevant_rank is not None and first_relevant_rank <= 3),
                        "hit_at_5": bool(first_relevant_rank is not None and first_relevant_rank <= 5),
                        "top_retrieved_pages": [r.chunk.page_number for r in retrieved],
                        "top_similarity_score": retrieved[0].similarity_score if retrieved else 0.0,
                    }
                )

            recall_at_3 = round(hits_at_3 / max(1, answerable_count), 4)
            recall_at_5 = round(hits_at_5 / max(1, answerable_count), 4)
            mrr = round(sum(reciprocal_ranks) / max(1, answerable_count), 4)
            avg_retrieved = round(sum(retrieved_counts) / max(1, len(retrieved_counts)), 2)

            summary = {
                "chunking_strategy": strategy.value,
                "recall_at_3": recall_at_3,
                "recall_at_5": recall_at_5,
                "mrr": mrr,
                "avg_chunks_retrieved": avg_retrieved,
                "chunk_count_per_document": total_chunks,
                "avg_chunk_size_tokens": avg_chunk_tokens,
                "avg_chunk_size_chars": avg_chunk_chars,
                "answerable_questions_evaluated": answerable_count,
                "total_questions": len(dataset.questions),
                "hits_at_3": hits_at_3,
                "hits_at_5": hits_at_5,
            }
            strategy_summaries.append(summary)
            detailed_results[strategy.value] = per_question_rows
            logger.info(
                "Strategy=%s | Recall@3=%.4f | Recall@5=%.4f | MRR=%.4f | Chunks=%d | AvgTokens=%.1f",
                strategy.value,
                recall_at_3,
                recall_at_5,
                mrr,
                total_chunks,
                avg_chunk_tokens,
            )

        report_payload = {
            "benchmark_name": "PolicyPilot Chunking Strategy Benchmark",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "document_filename": dataset.document_filename,
            "document_title": dataset.document_title,
            "total_pages": extraction.total_pages,
            "empty_pages": extraction.empty_pages,
            "embedding_model": self.settings.embedding_model_name,
            "top_k": top_k,
            "total_questions": len(dataset.questions),
            "answerable_questions": sum(
                1 for q in dataset.questions if q.question_type != QuestionType.UNANSWERABLE
            ),
            "unanswerable_questions": sum(
                1 for q in dataset.questions if q.question_type == QuestionType.UNANSWERABLE
            ),
            "strategies": strategy_summaries,
            "per_question_results": detailed_results,
        }

        self._write_benchmark_outputs(results_dir=results_dir, payload=report_payload)
        return report_payload

    @staticmethod
    def _write_benchmark_outputs(results_dir: Path, payload: Dict[str, Any]) -> Tuple[Path, Path, Path]:
        """Persist JSON, CSV, and Markdown benchmark reports into results_dir."""
        json_path = results_dir / "chunking_benchmark_results.json"
        csv_path = results_dir / "chunking_benchmark_comparison.csv"
        md_path = results_dir / "chunking_benchmark_report.md"

        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        strategies: List[Dict[str, Any]] = payload["strategies"]
        csv_fields = [
            "chunking_strategy",
            "recall_at_3",
            "recall_at_5",
            "mrr",
            "avg_chunks_retrieved",
            "chunk_count_per_document",
            "avg_chunk_size_tokens",
            "avg_chunk_size_chars",
            "hits_at_3",
            "hits_at_5",
            "answerable_questions_evaluated",
            "total_questions",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=csv_fields)
            writer.writeheader()
            for row in strategies:
                writer.writerow({k: row[k] for k in csv_fields})

        best_mrr = max(strategies, key=lambda s: (s["mrr"], s["recall_at_5"], s["recall_at_3"]))
        lines = [
            f"# {payload['benchmark_name']}",
            "",
            f"- **Document:** `{payload['document_filename']}` ({payload['document_title']}, {payload['total_pages']} pages)",
            f"- **Embedding Model:** `{payload['embedding_model']}`",
            f"- **Questions Evaluated:** {payload['total_questions']} total ({payload['answerable_questions']} answerable ground-truth, {payload['unanswerable_questions']} unanswerable)",
            f"- **Top-K Retrieval:** {payload['top_k']}",
            f"- **Generated (UTC):** {payload['generated_at_utc']}",
            "",
            "## Strategy Comparison Table",
            "",
            "| Strategy | Recall@3 | Recall@5 | MRR | Avg Chunks Retrieved | Chunk Count / Doc | Avg Chunk Size (Tokens) | Avg Chunk Size (Chars) |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for s in strategies:
            lines.append(
                f"| `{s['chunking_strategy']}` | {s['recall_at_3']:.4f} ({s['hits_at_3']}/{s['answerable_questions_evaluated']}) "
                f"| {s['recall_at_5']:.4f} ({s['hits_at_5']}/{s['answerable_questions_evaluated']}) "
                f"| {s['mrr']:.4f} | {s['avg_chunks_retrieved']:.2f} "
                f"| {s['chunk_count_per_document']} | {s['avg_chunk_size_tokens']:.1f} | {s['avg_chunk_size_chars']:.1f} |"
            )

        lines.extend(
            [
                "",
                "## Relevance Judgment Methodology",
                "",
                "A retrieved chunk is marked relevant **only** when both conditions hold:",
                "1. Its stored `page_number` matches the verified `expected_source_page` (or spans an immediate page boundary `±1` for multi-paragraph chunks).",
                "2. Its `original_text` contains the verified `relevant_source_paragraph` (exact substring, ≥65-char contiguous verbatim match on the exact page, or ≥70% ordered content-word coverage on the exact page).",
                "",
                "Unanswerable questions (`Q18`–`Q20`) have `expected_source_page = null` and are excluded from the Recall/MRR denominator while still recorded below for retrieval score auditing.",
                "",
                f"## Top Performing Strategy: `{best_mrr['chunking_strategy']}`",
                "",
                f"- **MRR:** {best_mrr['mrr']:.4f}",
                f"- **Recall@3:** {best_mrr['recall_at_3']:.4f}",
                f"- **Recall@5:** {best_mrr['recall_at_5']:.4f}",
                "",
                "## Per-Question Retrieval Breakdown",
                "",
                "| QID | Type | Expected Page | `fixed_size` Rank | `sentence_window` Rank | `section_aware` Rank |",
                "| :--- | :--- | :---: | :---: | :---: | :---: |",
            ]
        )

        per_q = payload["per_question_results"]
        for idx in range(len(per_q["fixed_size"])):
            q_fixed = per_q["fixed_size"][idx]
            q_sent = per_q["sentence_window"][idx]
            q_sec = per_q["section_aware"][idx]
            exp_page = q_fixed["expected_source_page"] or "N/A"
            r_fixed = str(q_fixed["first_relevant_rank"]) if q_fixed["first_relevant_rank"] else "Miss"
            r_sent = str(q_sent["first_relevant_rank"]) if q_sent["first_relevant_rank"] else "Miss"
            r_sec = str(q_sec["first_relevant_rank"]) if q_sec["first_relevant_rank"] else "Miss"
            if q_fixed["question_type"] == "unanswerable":
                r_fixed = r_sent = r_sec = "N/A (Unans.)"
            lines.append(
                f"| {q_fixed['question_id']} | `{q_fixed['question_type']}` | {exp_page} | {r_fixed} | {r_sent} | {r_sec} |"
            )

        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return json_path, csv_path, md_path

    def run_retrieval_comparison(
        self,
        strategy: ChunkingStrategy = ChunkingStrategy.SECTION_AWARE,
        top_k: int = 5,
        output_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Compare pure semantic, metadata-filtered semantic, and BM25+RRF hybrid retrieval."""
        dataset = self.load_dataset()
        pdf_path = Path(self.settings.data_directory) / dataset.document_filename
        if not pdf_path.exists():
            pdf_path = BACKEND_ROOT / "data" / dataset.document_filename
        if not pdf_path.exists():
            raise ResourceNotFoundError("PolicyPDF", str(pdf_path))

        results_dir = ensure_directory(
            output_dir or (Path(self.settings.evaluation_dataset_path).parent / "results")
        )
        benchmark_chroma_dir = Path(self.settings.data_directory) / ".benchmark_chroma"

        extractor = PDFExtractorService(self.settings)
        chunker = ChunkerService(self.settings)
        embedder = EmbeddingService(self.settings)
        vector_store = VectorStoreService(
            settings=self.settings,
            persist_directory=str(benchmark_chroma_dir),
        )
        retriever = RetrieverService(
            settings=self.settings,
            embedder=embedder,
            vector_store=vector_store,
        )

        document_id = Path(dataset.document_filename).stem
        collection_name = f"retrieval_cmp_{strategy.value}"
        vector_store.reset_collection(collection_name)

        extraction = extractor.extract_document(
            pdf_path=pdf_path,
            document_id=document_id,
            document_name=dataset.document_filename,
        )
        chunks = chunker.chunk_pages(extraction.pages, strategy=strategy)
        embeddings = embedder.embed_texts([c.text for c in chunks])
        vector_store.upsert_chunks(
            chunks=chunks,
            embeddings=embeddings,
            collection_name=collection_name,
        )

        def _extract_section_cue(question_text: str) -> Optional[str]:
            # Extract explicit section numbers or appendix/function names stated in the question
            sec_match = re.search(r"\bSection\s+(\d+(?:\.\d+)*)\b", question_text, re.IGNORECASE)
            if sec_match:
                return sec_match.group(1)
            app_match = re.search(r"\bAppendix\s+([A-Z])\b", question_text, re.IGNORECASE)
            if app_match:
                return f"Appendix {app_match.group(1).upper()}"
            if "GOVERN" in question_text:
                return "Govern"
            return None

        modes = [
            RetrievalMode.SEMANTIC,
            RetrievalMode.FILTERED_SEMANTIC,
            RetrievalMode.HYBRID,
        ]
        mode_summaries: List[Dict[str, Any]] = []
        per_mode_rows: Dict[str, List[Dict[str, Any]]] = {}

        for mode in modes:
            answerable_count = 0
            hits_at_3 = 0
            hits_at_5 = 0
            reciprocal_ranks: List[float] = []
            rows: List[Dict[str, Any]] = []

            for question in dataset.questions:
                section_cue = (
                    _extract_section_cue(question.question)
                    if mode == RetrievalMode.FILTERED_SEMANTIC
                    else None
                )
                retrieved = retriever.retrieve(
                    query=question.question,
                    top_k=top_k,
                    document_ids=[document_id],
                    chunking_strategy=strategy,
                    mode=mode,
                    section_filter=section_cue,
                    collection_name=collection_name,
                )

                first_rank: Optional[int] = None
                for rank, item in enumerate(retrieved, start=1):
                    if is_chunk_relevant(item.chunk, question):
                        first_rank = rank
                        break

                is_answerable = question.question_type != QuestionType.UNANSWERABLE
                if is_answerable:
                    answerable_count += 1
                    if first_rank is not None:
                        if first_rank <= 3:
                            hits_at_3 += 1
                        if first_rank <= 5:
                            hits_at_5 += 1
                        reciprocal_ranks.append(1.0 / first_rank)
                    else:
                        reciprocal_ranks.append(0.0)

                rows.append(
                    {
                        "question_id": question.question_id,
                        "question_type": question.question_type.value,
                        "section_filter_applied": section_cue,
                        "first_relevant_rank": first_rank,
                        "top_chunk_id": retrieved[0].chunk.chunk_id if retrieved else None,
                        "top_score": retrieved[0].similarity_score if retrieved else 0.0,
                    }
                )

            mode_summaries.append(
                {
                    "retrieval_mode": mode.value,
                    "chunking_strategy": strategy.value,
                    "recall_at_3": round(hits_at_3 / max(1, answerable_count), 4),
                    "recall_at_5": round(hits_at_5 / max(1, answerable_count), 4),
                    "mrr": round(sum(reciprocal_ranks) / max(1, answerable_count), 4),
                    "hits_at_3": hits_at_3,
                    "hits_at_5": hits_at_5,
                    "answerable_questions_evaluated": answerable_count,
                }
            )
            per_mode_rows[mode.value] = rows

        payload = {
            "benchmark_name": "PolicyPilot Retrieval Mode Comparison",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "document_filename": dataset.document_filename,
            "chunking_strategy": strategy.value,
            "total_chunks": len(chunks),
            "top_k": top_k,
            "modes": mode_summaries,
            "per_question_results": per_mode_rows,
        }

        (results_dir / "retrieval_comparison_results.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        with (results_dir / "retrieval_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
            fields = [
                "retrieval_mode",
                "chunking_strategy",
                "recall_at_3",
                "recall_at_5",
                "mrr",
                "hits_at_3",
                "hits_at_5",
                "answerable_questions_evaluated",
            ]
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(mode_summaries)

        md_lines = [
            "# PolicyPilot Retrieval Mode Comparison",
            "",
            f"- **Document:** `{dataset.document_filename}` ({len(chunks)} `{strategy.value}` chunks)",
            f"- **Top-K:** {top_k}",
            "",
            "| Retrieval Mode | Recall@3 | Recall@5 | MRR |",
            "| :--- | :---: | :---: | :---: |",
        ]
        for row in mode_summaries:
            md_lines.append(
                f"| `{row['retrieval_mode']}` | {row['recall_at_3']:.4f} ({row['hits_at_3']}/{row['answerable_questions_evaluated']}) "
                f"| {row['recall_at_5']:.4f} ({row['hits_at_5']}/{row['answerable_questions_evaluated']}) "
                f"| {row['mrr']:.4f} |"
            )
        (results_dir / "retrieval_comparison_report.md").write_text(
            "\n".join(md_lines) + "\n", encoding="utf-8"
        )
        return payload

    def run_benchmark(self, request: EvaluationRunRequest) -> EvaluationRunResponse:
        """Execute automated end-to-end RAG evaluation (next stage after chat/LLM wiring)."""
        _ = request
        raise StageNotImplementedError("Automated end-to-end RAG generation evaluation")
