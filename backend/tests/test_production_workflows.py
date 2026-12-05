"""Comprehensive production workflow and edge-case tests for PolicyPilot."""

from pathlib import Path
import re

import pymupdf
from fastapi.testclient import TestClient

from app.api.routes.query import get_answer_generator
from app.core.config import BACKEND_ROOT, Settings, get_settings
from app.main import create_app
from app.models.document import ChunkingStrategy
from app.services.answer_generator import AnswerGeneratorService
from app.services.citation_manager import ABSTENTION_TEXT
from app.services.conversation_memory import ConversationMemoryService
from app.services.llm_service import GeminiLLMService, LLMRawCitation, LLMStructuredOutput


def _make_pdf(path: Path, pages: list[tuple[str, str]]) -> Path:
    doc = pymupdf.open()
    for heading, body in pages:
        page = doc.new_page()
        if heading:
            page.insert_text((72, 72), heading, fontsize=16)
        if body:
            page.insert_text((72, 110), body, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


class _ContextEchoLLMClient:
    """Test double simulating Gemini structured JSON grounded solely in retrieved context."""

    def generate_structured(
        self, system_prompt: str, user_prompt: str, model_name: str
    ) -> LLMStructuredOutput:
        assert "Answer ONLY using the provided document context." in system_prompt
        if "cryptocurrency" in user_prompt.lower() or "moon" in user_prompt.lower():
            return LLMStructuredOutput(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
            )

        blocks = re.findall(
            r"chunk_id: ([^\n]+)\ndocument_name: ([^\n]+)\npage_number: (\d+)\nsection_heading: ([^\n]+)\nparagraph_number: (\d+)\nsource_text:\n([^\n]+)",
            user_prompt,
        )
        if not blocks:
            return LLMStructuredOutput(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
            )
        cid, dname, pg, sec, pnum, stxt = blocks[0]
        return LLMStructuredOutput(
            answer=f"According to {dname} (Page {pg}, {sec}): {stxt}",
            citations=[
                LLMRawCitation(
                    chunk_id=cid,
                    document_name=dname,
                    page_number=int(pg),
                    section=sec,
                    paragraph_number=int(pnum),
                    source_text=stxt,
                )
            ],
            confidence="high",
            found_in_documents=True,
        )


def test_duplicate_upload_rejected_then_allowed_after_delete(tmp_path: Path) -> None:
    """Uploading the identical PDF + strategy returns 409; deleting allows re-upload."""
    settings = Settings(
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)

    pdf_path = _make_pdf(
        tmp_path / "dup.pdf",
        [("1. Attendance", "Core hours run from 10 AM to 4 PM Tuesday through Thursday.")],
    )

    with pdf_path.open("rb") as f1:
        first = client.post(
            "/api/documents/upload",
            files={"file": ("dup.pdf", f1, "application/pdf")},
            data={"strategy": "section_aware"},
        )
    assert first.status_code == 201
    doc_id = first.json()["document"]["document_id"]

    with pdf_path.open("rb") as f2:
        dup = client.post(
            "/api/documents/upload",
            files={"file": ("dup.pdf", f2, "application/pdf")},
            data={"strategy": "section_aware"},
        )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_DOCUMENT"

    # Deleting removes vectors + registry entry, permitting clean re-upload
    deleted = client.delete(f"/api/documents/{doc_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted_vectors"] >= 1

    with pdf_path.open("rb") as f3:
        reupload = client.post(
            "/api/documents/upload",
            files={"file": ("dup.pdf", f3, "application/pdf")},
            data={"strategy": "section_aware"},
        )
    assert reupload.status_code == 201


def test_empty_blank_pdf_and_corrupt_pdf_rejected(tmp_path: Path) -> None:
    """0-byte, blank-page-only, and malformed PDFs return clean 422 errors."""
    settings = Settings(
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)

    blank_pdf = _make_pdf(tmp_path / "blank.pdf", [("", ""), ("", "")])
    with blank_pdf.open("rb") as fh:
        res_blank = client.post(
            "/api/documents/upload",
            files={"file": ("blank.pdf", fh, "application/pdf")},
        )
    assert res_blank.status_code == 422
    assert res_blank.json()["error"]["code"] == "OCR_REQUIRED"

    res_empty = client.post(
        "/api/documents/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert res_empty.status_code == 422
    assert res_empty.json()["error"]["code"] == "DOMAIN_VALIDATION_ERROR"

    res_corrupt = client.post(
        "/api/documents/upload",
        files={"file": ("corrupt.pdf", b"%PDF-broken-bytes", "application/pdf")},
    )
    assert res_corrupt.status_code == 422
    assert res_corrupt.json()["error"]["code"] == "DOMAIN_VALIDATION_ERROR"


def test_large_48_page_nist_pdf_index_all_strategies_and_chat_workflow(
    tmp_path: Path,
) -> None:
    """Full workflow on the 48-page NIST AI RMF PDF: index, retrieve, cite, and abstain."""
    settings = Settings(
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
        gemini_api_key="test-key",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    service = AnswerGeneratorService(
        settings=settings,
        llm_service=GeminiLLMService(settings=settings, client=_ContextEchoLLMClient()),
        memory_service=ConversationMemoryService(settings=settings),
    )
    app.dependency_overrides[get_answer_generator] = lambda: service
    client = TestClient(app)

    nist_pdf = BACKEND_ROOT / "data" / "NIST.AI.100-1.pdf"
    assert nist_pdf.exists()

    # Upload with section_aware strategy and verify 48 pages indexed
    with nist_pdf.open("rb") as fh:
        up = client.post(
            "/api/documents/upload",
            files={"file": ("NIST.AI.100-1.pdf", fh, "application/pdf")},
            data={"strategy": ChunkingStrategy.SECTION_AWARE.value},
        )
    assert up.status_code == 201
    up_data = up.json()
    assert up_data["document"]["total_pages"] == 48
    assert up_data["chunk_count"] >= 40
    doc_id = up_data["document"]["document_id"]

    # Ask an answerable question and verify real grounded citation
    ans = client.post(
        "/api/chat",
        json={
            "question": "What are the four functions of the AI RMF Core?",
            "document_ids": [doc_id],
            "top_k": 5,
            "retrieval_mode": "hybrid",
            "chunking_strategy": "section_aware",
        },
    )
    assert ans.status_code == 200
    ans_data = ans.json()
    assert ans_data["found_in_documents"] is True
    assert len(ans_data["citations"]) >= 1
    assert ans_data["citations"][0]["document_name"] == "NIST.AI.100-1.pdf"
    assert 1 <= ans_data["citations"][0]["page_number"] <= 48

    # Ask an unanswerable question and verify strict abstention
    unans = client.post(
        "/api/chat",
        json={
            "question": "What cryptocurrency tax rate applies to moon colonies?",
            "document_ids": [doc_id],
            "top_k": 3,
        },
    )
    assert unans.status_code == 200
    unans_data = unans.json()
    assert unans_data["found_in_documents"] is False
    assert unans_data["answer"] == ABSTENTION_TEXT
    assert unans_data["citations"] == []


def test_production_frontend_url_cors_and_degraded_health(tmp_path: Path) -> None:
    """FRONTEND_URL configures CORS automatically and missing dataset degrades health safely."""
    settings = Settings(
        frontend_url="https://policypilot-demo.vercel.app/",
        evaluation_dataset_path=str(tmp_path / "missing_questions.json"),
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
    )
    assert "https://policypilot-demo.vercel.app" in settings.resolved_cors_origins

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)

    res = client.get(
        "/api/health",
        headers={"Origin": "https://policypilot-demo.vercel.app"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "degraded"
    assert res.headers.get("access-control-allow-origin") == "https://policypilot-demo.vercel.app"

    # Verify Vercel deployment-specific subdomain preflight passes CORS regex
    preview_origin = "https://policypilot-3ucl3h260-aditisingh60s-projects.vercel.app"
    preflight = client.options(
        "/api/documents/NIST.AI.100-1/index",
        headers={
            "Origin": preview_origin,
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == preview_origin


def test_onnx_embedding_backend_normalized_384d() -> None:
    """ONNX low-memory embedding backend produces L2-normalized 384-d vectors."""
    import math
    from app.services.embedder import EmbeddingService

    embedder = EmbeddingService(Settings(embedding_backend="onnx"))
    assert embedder.embedding_dimension == 384
    vectors = embedder.embed_texts(
        [
            "Govern, Map, Measure, and Manage compose the AI RMF Core.",
            "Organizations should establish risk tolerance levels.",
        ],
        batch_size=8,
        normalize=True,
    )
    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    norm = math.sqrt(sum(v * v for v in vectors[0]))
    assert abs(norm - 1.0) < 1e-4
