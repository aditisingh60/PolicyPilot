"""Two independent accounts using real API, PDF, vector and chat stores."""
from uuid import UUID

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core import privacy
from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def private(tmp_path, monkeypatch):
    settings = Settings(
        environment="production", supabase_url="https://example.supabase.co",
        supabase_publishable_key="public-test-key", gemini_api_key="",
        data_directory=str(tmp_path), upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"), queries_per_minute=2,
    )

    async def provider(client, url, headers):
        assert url == "https://example.supabase.co/auth/v1/user"
        assert headers["apikey"] == "public-test-key"
        token = headers["Authorization"].split()[-1]
        if token == "offline":
            raise httpx.ConnectError("failure")
        if token not in ("alice", "bob", "email"):
            return httpx.Response(401)
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "id": str(UUID(int=1 if token == "alice" else 2)),
            "app_metadata": {"providers": ["email" if token == "email" else "google"]},
        })

    monkeypatch.setattr(privacy.httpx.AsyncClient, "get", provider)
    return settings


def login(name):
    return {"Authorization": "Bearer " + name}


def test_fail_closed(private):
    client = TestClient(create_app(private))
    for path in ("/api/documents", "/api/v1/chat/sessions", "/api/account"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=login("invalid")).status_code == 401
        assert client.get(path, headers=login("email")).status_code == 401
        assert client.get(path, headers=login("offline")).status_code == 503
    assert client.get("/api/account", headers=login("alice")).json()["user_id"] == str(UUID(int=1))
    disabled = TestClient(create_app(private.model_copy(update={"supabase_url": ""})))
    assert disabled.get("/api/documents").status_code == 503
    assert disabled.get("/api/ready").status_code == 503


def test_document_and_history_ownership(private):
    alice, bob = login("alice"), login("bob")
    with TestClient(create_app(private)) as api:
        # A real no-evidence response is saved without contacting Gemini.
        q = {"session_id": "same-session", "question": "Alice's private question"}
        assert api.post("/api/chat", headers=alice, json=q).status_code == 200
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), "Employees receive 16 weeks of paid parental leave after adoption.")
            pdf = doc.tobytes()
        result = api.post("/api/documents/upload", headers=alice,
                          files={"file": ("private.pdf", pdf, "application/pdf")})
        assert result.status_code == 201, result.text
        doc_id = result.json()["document"]["document_id"]

    with TestClient(create_app(private)) as api:
        url = "/api/v1/documents/" + doc_id
        assert doc_id not in api.get("/api/documents", headers=bob).text
        for suffix in ("/file", "/chunks", "/status"):
            assert api.get(url + suffix, headers=bob).status_code == 404
        assert api.post(url + "/index", headers=bob).status_code == 404
        assert api.delete(url, headers=bob).status_code == 404
        query = {"query": "parental leave", "document_ids": [doc_id]}
        for headers, expected in ((bob, 0), (alice, 1)):
            res = api.post("/api/documents/retrieve", headers=headers, json=query)
            assert res.json()["total_results"] == expected
        query["session_id"] = "search"
        assert api.post("/api/documents/retrieve", headers=alice, json=query).status_code == 200
        saved = api.get("/api/chat/sessions", headers=alice).json()[0]["turns"][-1]
        assert saved["search_only"] and saved["citations"][0]["document_id"] == doc_id
        api.delete("/api/chat/sessions/search", headers=alice)
        result = api.get(url + "/file", headers=alice)
        assert result.content == pdf and "no-store" in result.headers["cache-control"]
        assert api.get("/api/chat/sessions", headers=bob).json() == []
        api.delete("/api/chat/sessions/same-session", headers=bob)
        assert q["question"] in api.get("/api/chat/sessions", headers=alice).text
        api.delete("/api/chat/sessions/same-session", headers=alice)
        assert api.get("/api/chat/sessions", headers=alice).json() == []
        assert api.delete(url, headers=alice).status_code == 200


def test_generation_limits_share_aliases_but_not_accounts(private):
    client = TestClient(create_app(private))
    q = {"question": "Which policy?"}
    for path in ("/api/chat", "/api/v1/query"):
        assert client.post(path, headers=login("alice"), json=q).status_code == 200
    result = client.post("/api/query", headers=login("alice"), json=q)
    assert result.status_code == 429 and result.headers["retry-after"] == "60"
    assert client.post("/api/query", headers=login("bob"), json=q).status_code == 200


def test_public_defaults_require_authentication():
    settings = Settings(local_demo=False, environment="development",
                        supabase_url="", supabase_publishable_key="")
    assert privacy.requires_login(settings)
    assert not privacy.requires_login(settings.model_copy(update={"local_demo": True}))
    assert privacy.requires_login(settings.model_copy(update={
        "local_demo": True, "environment": "production",
    }))
