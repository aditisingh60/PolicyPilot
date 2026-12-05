"""Tests for Sentence Transformers embeddings, ChromaDB vector ops, retrieval, and deletion."""

import math
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.document import ChunkingStrategy, DocumentChunk
from app.services.embedder import EmbeddingService
from app.services.retriever import RetrieverService
from app.services.vector_store import VectorStoreService


def test_embedding_generation_batching_and_normalization() -> None:
    """EmbeddingService generates L2-normalized 384-d embeddings in batches."""
    embedder = EmbeddingService(Settings())
    texts = [
        "AI systems must be tested for reliability and robustness.",
        "Organizations should establish risk tolerance levels.",
    ]
    vectors = embedder.embed_texts(texts, batch_size=1, normalize=True)

    assert len(vectors) == 2
    assert len(vectors[0]) == embedder.embedding_dimension
    norm = math.sqrt(sum(v * v for v in vectors[0]))
    assert abs(norm - 1.0) < 1e-4

    query_vec = embedder.embed_query("What is risk tolerance?")
    assert len(query_vec) == len(vectors[0])


def test_vector_insertion_retrieval_metadata_and_deletion(tmp_path: Path) -> None:
    """ChromaDB upserts chunks, retrieves original_text & metadata, and deletes cleanly."""
    settings = Settings(chroma_persist_directory=str(tmp_path / "chroma"))
    embedder = EmbeddingService(settings)
    store = VectorStoreService(settings, persist_directory=str(tmp_path / "chroma"))

    chunks = [
        DocumentChunk(
            chunk_id="doc-a__section_aware__0001",
            document_id="doc-a",
            document_name="hr-leave.pdf",
            page_number=4,
            section_heading="3.1 Annual Leave",
            paragraph_number=2,
            chunking_strategy=ChunkingStrategy.SECTION_AWARE,
            original_text="Employees receive 22 days of paid annual leave per year.",
            text="[3.1 Annual Leave]\nEmployees receive 22 days of paid annual leave per year.",
            token_estimate=15,
        ),
        DocumentChunk(
            chunk_id="doc-b__section_aware__0001",
            document_id="doc-b",
            document_name="security-policy.pdf",
            page_number=9,
            section_heading="5.2 Password Rotation",
            paragraph_number=1,
            chunking_strategy=ChunkingStrategy.SECTION_AWARE,
            original_text="Multi-factor authentication is mandatory for all production systems.",
            text="[5.2 Password Rotation]\nMulti-factor authentication is mandatory for all production systems.",
            token_estimate=14,
        ),
    ]
    embeddings = embedder.embed_texts([c.text for c in chunks])
    inserted = store.upsert_chunks(chunks, embeddings)
    assert inserted == 2

    retriever = RetrieverService(settings=settings, embedder=embedder, vector_store=store)
    results = retriever.retrieve("How many days of paid annual leave do employees get?", top_k=2)

    assert len(results) == 2
    top = results[0].chunk
    assert top.document_id == "doc-a"
    assert top.document_name == "hr-leave.pdf"
    assert top.page_number == 4
    assert top.section_heading == "3.1 Annual Leave"
    assert top.paragraph_number == 2
    assert top.chunking_strategy == ChunkingStrategy.SECTION_AWARE
    assert top.original_text == "Employees receive 22 days of paid annual leave per year."

    # Verify document deletion removes only doc-a vectors
    deleted_count = store.delete_document("doc-a")
    assert deleted_count == 1
    assert store.get_document_chunks("doc-a") == []
    assert len(store.get_document_chunks("doc-b")) == 1


def test_api_upload_retrieve_and_delete_roundtrip(tmp_path: Path) -> None:
    """End-to-end API test: upload PDF -> inspect chunks -> retrieve -> delete document."""
    test_settings = Settings(
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    client = TestClient(app)

    pdf_path = tmp_path / "sample-hr.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "1. Parental Leave Policy", fontsize=16)
    page.insert_text(
        (72, 110),
        "Eligible employees receive 16 weeks of paid parental leave following birth or adoption.",
        fontsize=11,
    )
    doc.save(str(pdf_path))
    doc.close()

    with pdf_path.open("rb") as f:
        upload_res = client.post(
            "/api/v1/documents/upload",
            files={"file": ("sample-hr.pdf", f, "application/pdf")},
            data={"strategy": "section_aware"},
        )
    assert upload_res.status_code == 201
    upload_data = upload_res.json()
    doc_id = upload_data["document"]["document_id"]
    assert upload_data["document"]["status"] == "indexed"
    assert upload_data["document"]["total_pages"] == 1
    assert upload_data["chunk_count"] >= 1

    # Retrieve stored chunks
    chunks_res = client.get(f"/api/v1/documents/{doc_id}/chunks")
    assert chunks_res.status_code == 200
    assert len(chunks_res.json()) == upload_data["chunk_count"]

    # Retrieve via similarity search
    search_res = client.post(
        "/api/v1/documents/retrieve",
        json={"query": "How many weeks of paid parental leave are provided?", "top_k": 3},
    )
    assert search_res.status_code == 200
    search_data = search_res.json()
    assert search_data["total_results"] >= 1
    assert "16 weeks" in search_data["results"][0]["chunk"]["original_text"]

    # Delete document and verify vectors + metadata are removed
    del_res = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted_vectors"] >= 1
    assert del_res.json()["deleted_file"] is True

    after_del = client.get(f"/api/v1/documents/{doc_id}/chunks")
    assert after_del.status_code == 404
