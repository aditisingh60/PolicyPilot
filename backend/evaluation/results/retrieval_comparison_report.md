# PolicyPilot Retrieval Mode Comparison

- **Document:** `NIST.AI.100-1.pdf` (54 `section_aware` chunks)
- **Top-K:** 5

| Retrieval Mode | Recall@3 | Recall@5 | MRR |
| :--- | :---: | :---: | :---: |
| `semantic` | 0.8235 (14/17) | 0.9412 (16/17) | 0.8235 |
| `filtered_semantic` | 0.9412 (16/17) | 1.0000 (17/17) | 0.9265 |
| `hybrid` | 1.0000 (17/17) | 1.0000 (17/17) | 0.9314 |
