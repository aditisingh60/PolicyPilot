"""Verify persistence across independent backend processes using the same disk."""

import os
import subprocess
import sys
from pathlib import Path


def test_restart(tmp_path: Path) -> None:
    env = dict(os.environ, DATA_DIRECTORY=str(tmp_path),
               UPLOAD_DIRECTORY=str(tmp_path / "uploads"),
               CHROMA_PERSIST_DIRECTORY=str(tmp_path / "chroma"))
    setup = """
from fastapi.testclient import TestClient
from app.main import create_app
from pathlib import Path
import pymupdf
import os
root = Path(os.environ["DATA_DIRECTORY"])
client = TestClient(create_app())
"""
    upload = """
doc = pymupdf.open()
doc.new_page().insert_text((72, 72), "Employees receive 16 weeks of paid parental leave after adoption.")
pdf = doc.tobytes()
response = client.post("/api/v1/documents/upload",
                       files={"file": ("leave.pdf", pdf, "application/pdf")})
assert response.status_code == 201, response.text
(root / "expected-id").write_text(response.json()["document"]["document_id"])
(root / "expected-bytes").write_bytes(pdf)
"""
    verify = """
doc_id = (root / "expected-id").read_text()
assert doc_id in (root / "documents_registry.json").read_text()
assert client.get(f"/api/v1/documents/{doc_id}/file").content == (root / "expected-bytes").read_bytes()
response = client.post("/api/v1/documents/retrieve", json={"query": "How long is parental leave?"})
assert response.status_code == 200, response.text
chunk = response.json()["results"][0]["chunk"]
assert chunk["document_id"] == doc_id and "16 weeks" in chunk["original_text"]
"""
    for phase in (upload, verify):
        subprocess.run([sys.executable, "-c", setup + phase], env=env,
                       cwd=Path(__file__).resolve().parents[1], check=True, timeout=180)


def test_failed_replace_keeps_previous_store(tmp_path, monkeypatch):
    import pytest
    from app.utils.json_store import read_object, write_object

    path = tmp_path / "store.json"
    write_object(path, {"old": True})

    def stop(*args):
        raise OSError("disk error")

    monkeypatch.setattr(Path, "replace", stop)
    with pytest.raises(OSError):
        write_object(path, {"new": True})
    assert read_object(path) == {"old": True}
    assert list(tmp_path.iterdir()) == [path]
