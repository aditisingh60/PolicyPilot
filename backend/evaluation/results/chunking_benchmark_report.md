# PolicyPilot Chunking Strategy Benchmark

- **Document:** `NIST.AI.100-1.pdf` (Artificial Intelligence Risk Management Framework (AI RMF 1.0), 48 pages)
- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2`
- **Questions Evaluated:** 20 total (17 answerable ground-truth, 3 unanswerable)
- **Top-K Retrieval:** 5
- **Generated (UTC):** 2026-12-05T11:14:10.118905+00:00

## Strategy Comparison Table

| Strategy | Recall@3 | Recall@5 | MRR | Avg Chunks Retrieved | Chunk Count / Doc | Avg Chunk Size (Tokens) | Avg Chunk Size (Chars) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixed_size` | 0.8235 (14/17) | 0.8235 (14/17) | 0.7647 | 5.00 | 51 | 442.2 | 2270.4 |
| `sentence_window` | 0.8824 (15/17) | 0.8824 (15/17) | 0.8824 | 5.00 | 380 | 129.8 | 664.0 |
| `section_aware` | 0.8235 (14/17) | 0.9412 (16/17) | 0.8235 | 5.00 | 54 | 390.3 | 2002.8 |

## Relevance Judgment Methodology

A retrieved chunk is marked relevant **only** when both conditions hold:
1. Its stored `page_number` matches the verified `expected_source_page` (or spans an immediate page boundary `±1` for multi-paragraph chunks).
2. Its `original_text` contains the verified `relevant_source_paragraph` (exact substring, ≥65-char contiguous verbatim match on the exact page, or ≥70% ordered content-word coverage on the exact page).

Unanswerable questions (`Q18`–`Q20`) have `expected_source_page = null` and are excluded from the Recall/MRR denominator while still recorded below for retrieval score auditing.

## Top Performing Strategy: `sentence_window`

- **MRR:** 0.8824
- **Recall@3:** 0.8824
- **Recall@5:** 0.8824

## Per-Question Retrieval Breakdown

| QID | Type | Expected Page | `fixed_size` Rank | `sentence_window` Rank | `section_aware` Rank |
| :--- | :--- | :---: | :---: | :---: | :---: |
| Q01 | `direct_factual` | 7 | 2 | Miss | 4 |
| Q02 | `direct_factual` | 25 | 1 | 1 | 1 |
| Q03 | `direct_factual` | 22 | 1 | 1 | 2 |
| Q04 | `direct_factual` | 38 | 1 | 1 | 1 |
| Q05 | `direct_factual` | 29 | Miss | 1 | 4 |
| Q06 | `multi_paragraph` | 20 | 1 | 1 | 1 |
| Q07 | `multi_paragraph` | 14 | 1 | 1 | 1 |
| Q08 | `multi_paragraph` | 13 | 1 | 1 | 1 |
| Q09 | `multi_paragraph` | 26 | 1 | 1 | 1 |
| Q10 | `conditional_exception` | 13 | Miss | Miss | Miss |
| Q11 | `conditional_exception` | 22 | 1 | 1 | 1 |
| Q12 | `conditional_exception` | 12 | 1 | 1 | 1 |
| Q13 | `conditional_exception` | 13 | 1 | 1 | 1 |
| Q14 | `numerical` | 3 | Miss | 1 | 1 |
| Q15 | `numerical` | 14 | 1 | 1 | 1 |
| Q16 | `numerical` | 23 | 1 | 1 | 1 |
| Q17 | `numerical` | 47 | 2 | 1 | 1 |
| Q18 | `unanswerable` | N/A | N/A (Unans.) | N/A (Unans.) | N/A (Unans.) |
| Q19 | `unanswerable` | N/A | N/A (Unans.) | N/A (Unans.) | N/A (Unans.) |
| Q20 | `unanswerable` | N/A | N/A (Unans.) | N/A (Unans.) | N/A (Unans.) |
