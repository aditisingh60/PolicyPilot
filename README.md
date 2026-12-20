# PolicyPilot – AI-Powered Policy Intelligence System

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168.3-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)

---

[Open the demo](https://policypilot-eight.vercel.app) · [Screenshots](#16-screenshots)

**Demo status at last check** — NIST indexing and retrieval succeeded. Gemini denied generation with HTTP 403 because the Google project lacked free-tier access. This revision includes a source-search fallback. The public deployment may still run earlier code. Only use public samples in the shared demo.

## Private workspaces

[Weekly release checklist and Supabase setup](docs/RELEASE.md)

Production requires Google sign-in through Supabase. PDFs and chats stay on the private backend volume. The API verifies each bearer token and assigns the account’s storage and search collection. The local demo mode is for one person only.

![Sign-in screen](docs/screenshots/login.png)

## 1. Project Overview

**PolicyPilot** is a full-stack Retrieval-Augmented Generation (RAG) platform designed for querying lengthy policy PDFs (compliance manuals, university handbooks, government standards, and HR policies) in natural language. The system checks citation metadata against retrieved passages and returns clickable citations pointing to the exact **document name, page number, section heading, paragraph number, chunk ID, and verbatim passage**, viewable directly inside an embedded PDF.js inspector.

---

## 2. Problem Statement

Organizations rely on dense, multi-page policy documents where traditional keyword search misses semantic intent and generic LLM chatbots frequently hallucinate rules, misquote numbers, or fabricate page references. PolicyPilot solves this by pairing structure-preserving PDF extraction, hybrid dense + lexical retrieval, strict citation validation, and an interactive PDF verification workflow.

---

## 3. Features

- **Resilient PDF Ingestion:** PyMuPDF extraction with page-number preservation, font/TOC-based heading detection, paragraph segmentation, blank-page handling, corrupt-PDF rejection, SHA-256 duplicate-upload detection (`409 Conflict`), and automatic scanned/image-only PDF detection (`422 OCR_REQUIRED`).
- **Three Chunking Strategies:** Independent implementations of **Fixed-Size**, **Sentence-Window**, and **Section-Aware** chunking, all preserving mandatory 8-field citation provenance.
- **Hybrid Retrieval Engine:** Supports pure semantic search, metadata-filtered semantic search (`document_ids`, `section_filter`, `page_numbers`), and **BM25 + Dense Cosine Reciprocal Rank Fusion (RRF)**.
- **Strict Grounding & Citation Validation:** Enforces structured JSON output via Google Gemini (`gemini-2.5-flash`) and validates every citation server-side against retrieved ChromaDB chunks—rejecting altered page/paragraph numbers or fabricated chunk IDs.
- **Document-Scoped Conversational Memory:** Persists multi-turn sessions isolated strictly by `(session_id, sorted(document_ids))` so switching document scopes never leaks cross-policy context.
- **Interactive PDF.js Citation Viewer:** Clicking any citation opens the source PDF in `react-pdf`, jumps directly to the cited page, and highlights matching text from the supporting passage.
- **Built-in Evaluation Dashboard:** Visualizes real measured **Recall@3**, **Recall@5**, **MRR**, chunk counts, and run history against a verified 20-question benchmark.

---

## 4. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, Lucide Icons, `react-pdf` (`pdfjs-dist`), Recharts |
| **Backend** | Python 3.12, FastAPI, Pydantic v2 / `pydantic-settings`, Uvicorn |
| **PDF Parsing** | PyMuPDF (`pymupdf`) |
| **Embeddings** | Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`, 384-dim, L2-normalized) |
| **Vector Store** | ChromaDB (`PersistentClient`, cosine similarity) + Pure-Python Okapi BM25 |
| **LLM** | Google Gemini API (`google-genai`, structured JSON schema) |
| **Deployment** | Docker + Render (Web Service + Persistent Disk) for Backend; Vercel for Frontend |

---

## 5. Architecture

```mermaid
flowchart LR
    U[User Browser<br/>React + Vite + PDF.js] -->|HTTPS / REST| API[FastAPI Backend<br/>Uvicorn]

    subgraph Ingestion Pipeline
        API -->|/api/documents/upload| PDF[PyMuPDF Extractor<br/>Pages · Headings · OCR Check]
        PDF --> CHK[3 Chunkers<br/>Fixed · Window · Section-Aware]
        CHK --> EMB[Sentence Transformers<br/>all-MiniLM-L6-v2]
        EMB --> VDB[(ChromaDB<br/>Persistent Disk)]
    end

    subgraph RAG Query & Verification Pipeline
        API -->|/api/chat| MEM[Document-Scoped<br/>Conversation Memory]
        MEM --> RET[Retriever<br/>Semantic · Filtered · BM25+RRF]
        VDB --> RET
        RET --> CTX[Context Builder<br/>Dedup · Boundaries · Token Cap]
        CTX --> LLM[Gemini API<br/>Structured JSON Output]
        LLM --> CIT[Citation Manager<br/>Chunk ID · Page · Para Validator]
        CIT --> API
    end

    API -->|/api/documents/:id/file| U
```

### Repository Structure

```text
PolicyPilot/
├── backend/
│   ├── app/
│   │   ├── api/routes/         # documents.py, query.py, evaluation.py, health.py
│   │   ├── core/               # config.py, exceptions.py, logging.py
│   │   ├── models/             # Pydantic schemas (document, query, evaluation, common)
│   │   ├── services/           # pdf_extractor, chunker, embedder, vector_store,
│   │   │                       # retriever, context_builder, llm_service,
│   │   │                       # citation_manager, conversation_memory,
│   │   │                       # answer_generator, document_registry, evaluator
│   │   ├── utils/              # file_utils.py, text_utils.py
│   │   └── main.py             # FastAPI app factory, CORS, /api & /api/v1 routers
│   ├── data/NIST.AI.100-1.pdf  # Official 48-page reference policy PDF
│   ├── evaluation/             # questions.json, benchmark runners, results/
│   ├── tests/                  # 29 unit & integration tests (pytest)
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.ts       # Env-driven typed API client
│   │   ├── components/         # landing/, layout/, dashboard/, documents/,
│   │   │                       # chat/, pdf/, evaluation/, settings/, ui/
│   │   ├── types/api.ts
│   │   └── App.tsx
│   ├── vercel.json
│   └── package.json
├── render.yaml
├── .env.example
├── .gitignore
└── README.md
```

---

## 6. Complete RAG Workflow

1. **Upload & Validation:** Client uploads a `.pdf` file (`POST /api/documents/upload`). The backend checks extension, byte size, SHA-256 duplicate hash (`409` if duplicate), and selectable text (`422 OCR_REQUIRED` if scanned).
2. **Structured Extraction & Chunking:** PyMuPDF extracts 1-indexed pages, identifies headings via TOC/font metadata, and segments paragraphs before running the chosen chunker.
3. **Embedding & Persistence:** Passages are batch-encoded into L2-normalized 384-d vectors and stored in persistent ChromaDB alongside all 8 mandatory citation metadata fields (`document_id`, `document_name`, `chunk_id`, `page_number`, `section_heading`, `paragraph_number`, `chunking_strategy`, `original_text`).
4. **Scoped Query & Hybrid Retrieval:** `POST /api/chat` loads document-scoped conversation history, contextualizes follow-ups for retrieval, and ranks chunks via dense cosine similarity + Okapi BM25 fused with Reciprocal Rank Fusion (RRF).
5. **Context Construction:** `ContextBuilderService` deduplicates chunks, preserves explicit `=== DOCUMENT START / END ===` boundaries, attaches provenance headers, and enforces `MAX_CONTEXT_TOKENS` by dropping lower-ranked whole passages rather than stripping citation metadata.
6. **Grounded Synthesis & Verification:** Gemini returns schema-validated JSON (`answer`, `citations`, `confidence`, `found_in_documents`). `CitationManagerService` verifies every citation against the retrieved chunks before returning the response.

---

## 7. Chunking Strategy Explanations

| Strategy | How It Works | Strengths & Tradeoffs |
| :--- | :--- | :--- |
| **`fixed_size`** | Packs paragraphs up to ~500 tokens with configurable overlap (default 75 tokens); splits oversized paragraphs along sentence boundaries. | Compact index (`51` chunks on NIST PDF), but can group adjacent unrelated topics. |
| **`sentence_window`** | Segments prose with abbreviation/decimal protection and builds sliding 3-sentence core windows expanded by ±1 surrounding context sentence within the same section. | Highest precision / MRR (`0.8824`), at the cost of ~7× more vectors (`380` chunks). |
| **`section_aware`** | Groups paragraphs under detected `section_heading` boundaries across pages; applies secondary paragraph/sentence splitting with overlap when a section exceeds 600 tokens. | Best Recall@5 (`0.9412` semantic, `1.0000` hybrid) with a compact index (`54` chunks). |

---

## 8. Embedding & Retrieval Methodology

- **Embeddings:** `sentence-transformers/all-MiniLM-L6-v2` produces 384-dimensional L2-normalized embeddings in batches (`batch_size=32`), loaded offline-first from cache.
- **Three Retrieval Modes:**
  1. **`semantic`:** Pure dense cosine similarity in ChromaDB.
  2. **`filtered_semantic`:** Dense search constrained by metadata (`document_ids`, `chunking_strategy`, `page_numbers`, and/or `section_filter`).
  3. **`hybrid`:** Combines dense ChromaDB ranking with Okapi BM25 (`k1=1.5`, `b=0.75`) tokenized to preserve policy identifiers (e.g., `1.2.3`, `P.L. 116-283`, `GOVERN 6.2`) using Reciprocal Rank Fusion ($k=60$, weights `0.6` semantic / `0.4` lexical).

---

## 9. Citation Mechanism

Every chunk retains `document_id`, `document_name`, `chunk_id`, `page_number`, `section_heading`, `paragraph_number`, `chunking_strategy`, and `original_text`. During generation, `CitationManagerService` enforces:
- Each `chunk_id` in the LLM response must exist in the retrieved candidate set.
- Returned `page_number`, `paragraph_number`, and `document_name` must match the authoritative ChromaDB record.
- Returned `source_text` is populated canonically from `chunk.original_text` so quotes cannot drift or be altered.

---

## 10. Hallucination Prevention

- **System Prompt Constraints:** Explicitly forbids outside knowledge and instructs Gemini to respond `'Not found in the provided documents.'` when evidence is missing.
- **Zero-Retrieval Short-Circuit:** Empty retrieval results return `"Not found in the provided documents."` (`found_in_documents=false`, `citations=[]`, `confidence="none"`) without invoking the LLM.
- **Post-Generation Safeguard:** If the LLM outputs an answer whose citations all fail verification, `CitationManagerService` automatically rejects the unverified claim and downgrades the response to `"Not found in the provided documents."`.
- **Isolated Conversational Memory:** History is keyed by `(session_id, sorted(document_ids))` and passed strictly for pronoun/follow-up resolution—never as factual policy evidence.

---

## 11. Evaluation Metrics & Actual Results

Evaluated against a **verified 20-question benchmark** ([questions.json](backend/evaluation/questions.json)) grounded in the official 48-page **NIST AI Risk Management Framework (AI RMF 1.0)** (`NIST.AI.100-1.pdf`, `https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf`):
- **Question Mix:** 5 `direct_factual`, 4 `multi_paragraph`, 4 `conditional_exception`, 4 `numerical`, and 3 `unanswerable` (excluded from Recall/MRR denominators, used to audit abstention).
- **Strict Relevance Criterion:** A chunk counts as relevant **only** if its `page_number` matches the verified `expected_source_page` (±1 for cross-page chunks) **and** its `original_text` contains the verified `relevant_source_paragraph`.

### Chunking Strategy Comparison (`top_k=5`, `semantic` retrieval)

| Chunking Strategy | Recall@3 | Recall@5 | MRR | Chunk Count / Doc | Avg Tokens / Chunk | Avg Chars / Chunk |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixed_size` | 0.8235 (14/17) | 0.8235 (14/17) | 0.7647 | 51 | 442.24 | 2270.41 |
| `sentence_window` | **0.8824** (15/17) | 0.8824 (15/17) | **0.8824** | 380 | 129.77 | 663.99 |
| `section_aware` | 0.8235 (14/17) | **0.9412** (16/17) | 0.8235 | 54 | 390.28 | 2002.80 |

### Retrieval Mode Comparison (`top_k=5`, `section_aware` chunks)

| Retrieval Mode | Recall@3 | Recall@5 | MRR |
| :--- | :---: | :---: | :---: |
| `semantic` | 0.8235 (14/17) | 0.9412 (16/17) | 0.8235 |
| `filtered_semantic` | 0.9412 (16/17) | 1.0000 (17/17) | 0.9265 |
| `hybrid` (Dense + BM25 RRF) | **1.0000** (17/17) | **1.0000** (17/17) | **0.9314** |

> Full generated outputs are stored in [chunking_benchmark_report.md](backend/evaluation/results/chunking_benchmark_report.md) and [retrieval_comparison_report.md](backend/evaluation/results/retrieval_comparison_report.md).

---

## 12. Local Setup Instructions

### Prerequisites
- Python **3.11 or 3.12**
- Node.js **22+** & npm
- A Google Gemini API key (`GEMINI_API_KEY`) for live answer synthesis

### Backend
```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=your-real-key

cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-onnx.lock
export EMBEDDING_BACKEND=onnx

# Run automated test suite
pytest

# Start FastAPI server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend
```bash
cd frontend
cp .env.example .env.local
npm ci
npm run lint && npm run build
npm run dev
```
Open `http://localhost:5173`.

---

## 13. Environment Variables

| Variable | Scope | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Backend | Google Gemini API key (required for `/api/chat` and `/api/query`) |
| `GEMINI_MODEL` | Backend | Model identifier (default `gemini-2.5-flash`) |
| `CHROMA_PERSIST_DIRECTORY` | Backend | Persistent ChromaDB directory (e.g. `/var/data/policypilot/chroma`) |
| `DATA_DIRECTORY` | Backend | Persistent document registry & sessions directory |
| `UPLOAD_DIRECTORY` | Backend | Persistent uploaded PDF storage directory |
| `FRONTEND_URL` | Backend | Production frontend origin automatically added to CORS |
| `CORS_ORIGINS` | Backend | Comma-separated allowed origins |
| `VITE_API_BASE_URL` | Frontend | Deployed backend base URL (no trailing slash) |
| `VITE_API_PREFIX` | Frontend | API prefix (default `/api`) |

---

## 14. API Documentation

In private mode include an Authorization bearer header from Supabase for application routes. Health and readiness remain public. GET /api/account returns the verified user ID.

Interactive OpenAPI/Swagger docs are available at `/docs` on the running backend. All routes are served under `/api` (and `/api/v1` for backward compatibility):

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health, Gemini key status, benchmark count, module configuration |
| `GET` | `/api/ready` | Tests writable storage, model inference and Chroma access. Returns 503 on failure. Gemini access is checked separately. |
| `POST` | `/api/documents/upload` | Upload PDF (`file`, `strategy`); validates, extracts, chunks, embeds, indexes (`409` on duplicate, `422` on scanned/invalid PDF) |
| `GET` | `/api/documents` | List indexed, uploaded, and bundled reference PDFs |
| `GET` | `/api/documents/{document_id}/status` | Metadata and live ChromaDB vector count for a document |
| `GET` | `/api/documents/{document_id}/chunks` | Retrieve stored chunks, `original_text`, and metadata |
| `GET` | `/api/documents/{document_id}/file` | Stream inline PDF binary for the `react-pdf` citation viewer |
| `POST` | `/api/documents/{document_id}/index` | Index an existing reference PDF into ChromaDB |
| `POST` | `/api/documents/retrieve` | Direct retrieval debugging across `semantic`, `filtered_semantic`, or `hybrid` |
| `DELETE` | `/api/documents/{document_id}` | Delete document vectors from ChromaDB, uploaded PDF, and registry |
| `POST` | `/api/chat` | Document-scoped conversational RAG with validated citations |
| `GET` | `/api/chat/sessions` | List persisted chat sessions |
| `DELETE` | `/api/chat/sessions/{session_id}` | Clear conversation history |
| `GET` | `/api/evaluation/dataset` | Return the 20 verified evaluation questions |
| `GET` | `/api/evaluation/results` | Return persisted benchmark metrics and run history |
| `POST` | `/api/evaluation/run-chunking` | Execute chunking benchmark live across all 3 strategies |
| `POST` | `/api/evaluation/run-retrieval` | Execute retrieval comparison live across all 3 modes |

---

## 15. Deployment Instructions & Links

> **Deployment Status:**
> - **Frontend (Vercel — LIVE):** https://policypilot-eight.vercel.app
> - **Backend health** — https://policypilot-api-9rna.onrender.com/api/health

### Storage and upgrades

The included Render Blueprint requests paid Starter compute and a 5 GB disk. Review charges before syncing. The existing demo's disk status is unverified. Use public sample PDFs only because documents are shared across visitors.

For an existing service, **save original PDFs before restarting or changing plans**. A new disk starts empty. Re-upload saved PDFs to rebuild the index. Previous chats are not automatically migrated. Confirm the disk and all three directory variables match render.yaml, then upload a sample, restart and verify its PDF and search results.

For authenticated local persistence, configure SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and GEMINI_API_KEY in the root .env and run `docker compose up --build` from the repository root. The backend listens at http://localhost:8000. The named volume stores PDFs, metadata, conversation history and Chroma indexes across container replacements. Avoid `docker compose down -v` because it deletes the volume. Keep separate backups.

The ONNX backend uses ChromaDB 1.5.9 with tokenizers 0.22.2. Run `EMBEDDING_BACKEND=onnx python -m pytest -q` from backend after installing requirements. The restart test uploads a PDF in one process and verifies it in another.

### Step 1: Push / Clone from GitHub
```bash
git clone https://github.com/aditisingh60/PolicyPilot.git
cd PolicyPilot
```

### Step 2: Deploy Backend on Render
1. Log in to [Render](https://render.com/) → **New +** → **Blueprint** and select your GitHub repository (`render.yaml` is detected automatically).
2. `render.yaml` provisions `policypilot-api` using `backend/Dockerfile`, mounts a 5 GB persistent disk at `/var/data/policypilot`, and points `CHROMA_PERSIST_DIRECTORY` and `UPLOAD_DIRECTORY` to that disk.
3. In Render **Environment Variables**, set:
   - `GEMINI_API_KEY` = your Google Gemini API key
   - `FRONTEND_URL` = your Vercel URL (once created in Step 3, e.g. `https://policypilot.vercel.app`)
4. Configure [Google and Supabase](docs/RELEASE.md). Supply a short-lived POLICYPILOT_ACCESS_TOKEN in the shell for authenticated smoke checks. Wait for `/api/ready` to return HTTP 200. Index NIST.AI.100-1.pdf under Documents, then run the following from the repository root with the backend environment active. Replace the URL for a different deployment. Omit `--generate` for retrieval only. Generation uses one provider request and may incur costs.

```bash
python backend/scripts/check_nist.py https://policypilot-api-9rna.onrender.com/api --generate
```

For a fresh Linux Python 3.12 ONNX lock, run `uv pip compile requirements-onnx.in --no-header -o requirements-onnx.lock` in backend. The Docker image and CI use this lock. The optional PyTorch backend requires the separate requirements.txt installation. Keep one backend worker for the file-based stores. Source-search turns are saved with their citations when a session ID is provided.

### Step 3: Deploy Frontend on Vercel
1. Log in to [Vercel](https://vercel.com/) → **Add New Project** → import the repository.
2. Set **Root Directory** to `frontend` (Vercel automatically reads `frontend/vercel.json`).
3. Add **Environment Variables**:
   - `VITE_API_BASE_URL` = your Render backend URL (e.g. `https://policypilot-api-9rna.onrender.com`)
   - `VITE_API_PREFIX` = `/api`
4. Deploy, then copy the final `https://...vercel.app` URL into Render's `FRONTEND_URL` variable so production CORS permits requests.

---

## 16. Screenshots

Local browser captures with the included NIST PDF. The source search example runs without a Gemini key.

![Landing page](docs/screenshots/landing.png)
![Indexed document workspace](docs/screenshots/workspace.png)
![NIST source search](docs/screenshots/chat-citations.png)
![Page 25 in the PDF viewer](docs/screenshots/pdf.png)
![Evaluation dashboard](docs/screenshots/evaluation.png)

## 17. Future Improvements

- **OCR Pipeline Fallback:** Integrate Tesseract or cloud Document AI for scanned image-only PDFs currently flagged with `422 OCR_REQUIRED`.
- **Cross-Encoder Reranking:** Add a lightweight cross-encoder reranker (e.g., `ms-marco-MiniLM-L-6-v2`) atop RRF candidate pools for even sharper Rank-1 precision.
- **SSE Token Streaming:** Stream Gemini answer tokens over Server-Sent Events followed by a final verified-citation event.
- **Team workspaces** Add organization roles and controlled sharing across accounts.
