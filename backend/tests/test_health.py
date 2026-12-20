"""API integration tests for health, documents, status, evaluation dataset, and chat guards."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    """Root endpoint exposes service metadata and health link."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert "PolicyPilot" in payload["service"]
    assert payload["health"] == "/api/v1/health"


def test_health_endpoints_on_both_api_prefixes() -> None:
    """Both /api/health and /api/v1/health report ready pipeline modules."""
    for path in ("/api/health", "/api/v1/health"):
        response = client.get(path)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["stage"] == "stage_3_rag_pipeline"
        assert data["evaluation_dataset_loaded"] is True
        assert data["evaluation_question_count"] == 20
        assert len(data["modules"]) == 8
        by_name = {mod["name"]: mod["status"] for mod in data["modules"]}
        for ready_mod in (
            "pdf_extractor",
            "chunker",
            "embedder",
            "vector_store",
            "retriever",
            "citation_manager",
            "evaluator",
        ):
            assert by_name[ready_mod] == "ready"


def test_evaluation_dataset_endpoint() -> None:
    """Evaluation dataset endpoint returns all 20 verified questions and all 5 types."""
    response = client.get("/api/v1/evaluation/dataset")
    assert response.status_code == 200
    data = response.json()
    assert data["total_questions"] == 20
    assert data["document_filename"] == "NIST.AI.100-1.pdf"
    assert set(data["breakdown_by_type"].keys()) == {
        "direct_factual",
        "multi_paragraph",
        "conditional_exception",
        "numerical",
        "unanswerable",
    }


def test_documents_list_and_status_endpoints() -> None:
    """Documents list and status endpoints expose the reference policy PDF."""
    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    data = list_res.json()
    assert data["total"] >= 1
    filenames = [doc["filename"] for doc in data["documents"]]
    assert "NIST.AI.100-1.pdf" in filenames

    status_res = client.get("/api/documents/NIST.AI.100-1/status")
    assert status_res.status_code == 200
    assert status_res.json()["document_name"] == "NIST.AI.100-1.pdf"


def test_upload_rejects_non_pdf() -> None:
    """Upload endpoint rejects non-PDF uploads with 422 domain error."""
    response = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "DOMAIN_VALIDATION_ERROR"


def test_evaluation_results_and_pdf_file_and_sessions_endpoints() -> None:
    """Evaluation results, PDF file streaming, and chat sessions endpoints respond cleanly."""
    eval_res = client.get("/api/evaluation/results")
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["chunking_benchmark"] is not None
    assert eval_data["retrieval_comparison"] is not None

    pdf_res = client.get("/api/documents/NIST.AI.100-1/file")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content[:4] == b"%PDF"

    sessions_res = client.get("/api/chat/sessions")
    assert sessions_res.status_code == 200
    assert isinstance(sessions_res.json(), list)


def test_readiness(tmp_path, monkeypatch):
    from app.api.routes import health
    from app.core.config import Settings, get_settings
    from app.main import create_app

    settings = Settings(data_directory=str(tmp_path), upload_directory=str(tmp_path / "pdf"),
                        chroma_persist_directory=str(tmp_path / "db"), gemini_api_key="")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as local:
        result = local.get("/api/ready")
        assert result.status_code == 200 and result.json()["gemini"] == "missing"

        def fail(_):
            raise OSError("sensitive detail")

        monkeypatch.setattr(health, "_storage_probe", fail)
        result = local.get("/api/ready")
        assert result.status_code == 503 and result.json()["checks"]["storage"] is False
        assert "sensitive detail" not in result.text
