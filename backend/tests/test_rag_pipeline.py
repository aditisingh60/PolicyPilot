"""Comprehensive tests for RAG retrieval, context builder, Gemini citations, memory, and edge cases."""

from pathlib import Path
from typing import Callable, List

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.routes.query import get_answer_generator
from app.core.config import Settings, get_settings
from app.core.exceptions import MissingAPIKeyError
from app.main import create_app
from app.models.document import ChunkingStrategy, DocumentChunk, RetrievedChunk
from app.models.query import ChatRequest, RetrievalMode
from app.services.answer_generator import AnswerGeneratorService
from app.services.citation_manager import ABSTENTION_TEXT, CitationManagerService
from app.services.context_builder import ContextBuilderService
from app.services.conversation_memory import ConversationMemoryService
from app.services.embedder import EmbeddingService
from app.services.llm_service import (
    POLICY_PILOT_SYSTEM_PROMPT,
    GeminiLLMService,
    LLMRawCitation,
    LLMStructuredOutput,
)
from app.services.retriever import RetrieverService
from app.services.vector_store import VectorStoreService


class FakeLLMClient:
    """Deterministic test double verifying prompt rules and returning structured outputs."""

    def __init__(self, handler: Callable[[str, str], LLMStructuredOutput]) -> None:
        self.handler = handler
        self.calls: List[dict] = []

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        model_name: str,
    ) -> LLMStructuredOutput:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model_name": model_name,
            }
        )
        return self.handler(system_prompt, user_prompt)


def _create_policy_pdf(path: Path, sections: List[tuple[str, str]]) -> Path:
    """Create a multi-page policy PDF with one heading + paragraph per page."""
    doc = pymupdf.open()
    for heading, body in sections:
        page = doc.new_page()
        page.insert_text((72, 72), heading, fontsize=16)
        page.insert_text((72, 110), body, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


def _make_test_app(tmp_path: Path, api_key: str = "") -> tuple[TestClient, Settings]:
    settings = Settings(
        data_directory=str(tmp_path / "data"),
        upload_directory=str(tmp_path / "uploads"),
        chroma_persist_directory=str(tmp_path / "chroma"),
        gemini_api_key=api_key,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app), settings


def test_retrieval_modes_semantic_filtered_and_hybrid(tmp_path: Path) -> None:
    """Retriever supports semantic, metadata-filtered, and BM25+RRF hybrid modes."""
    settings = Settings(chroma_persist_directory=str(tmp_path / "chroma"))
    embedder = EmbeddingService(settings)
    store = VectorStoreService(settings, persist_directory=str(tmp_path / "chroma"))

    chunks = [
        DocumentChunk(
            chunk_id="doc1__section_aware__0001",
            document_id="doc1",
            document_name="hr_policy.pdf",
            page_number=2,
            section_heading="1.1 Annual Leave",
            paragraph_number=1,
            chunking_strategy=ChunkingStrategy.SECTION_AWARE,
            original_text="Full-time staff accrue 20 days of annual leave per calendar year.",
            text="[1.1 Annual Leave]\nFull-time staff accrue 20 days of annual leave per calendar year.",
            token_estimate=16,
        ),
        DocumentChunk(
            chunk_id="doc1__section_aware__0002",
            document_id="doc1",
            document_name="hr_policy.pdf",
            page_number=5,
            section_heading="2.3 Emergency Exception P.L. 99-40",
            paragraph_number=2,
            chunking_strategy=ChunkingStrategy.SECTION_AWARE,
            original_text="Under Exception P.L. 99-40, emergency bereavement leave grants 5 additional paid days.",
            text="[2.3 Emergency Exception P.L. 99-40]\nUnder Exception P.L. 99-40, emergency bereavement leave grants 5 additional paid days.",
            token_estimate=20,
        ),
    ]
    embeddings = embedder.embed_texts([c.text for c in chunks])
    store.upsert_chunks(chunks, embeddings)

    retriever = RetrieverService(settings=settings, embedder=embedder, vector_store=store)

    sem = retriever.retrieve("How many annual leave days?", top_k=2, mode=RetrievalMode.SEMANTIC)
    assert len(sem) == 2
    assert sem[0].chunk.page_number == 2

    filtered = retriever.retrieve(
        "paid days",
        top_k=2,
        mode=RetrievalMode.FILTERED_SEMANTIC,
        section_filter="2.3",
        page_numbers=[5],
    )
    assert len(filtered) == 1
    assert filtered[0].chunk.chunk_id == "doc1__section_aware__0002"

    hybrid = retriever.retrieve(
        "What does P.L. 99-40 grant?",
        top_k=2,
        mode=RetrievalMode.HYBRID,
    )
    assert len(hybrid) >= 1
    assert hybrid[0].chunk.chunk_id == "doc1__section_aware__0002"


def test_context_builder_deduplicates_preserves_boundaries_and_budget() -> None:
    """ContextBuilder removes duplicates, keeps document boundaries, and respects token limit."""
    c1 = DocumentChunk(
        chunk_id="docA__section_aware__0001",
        document_id="docA",
        document_name="Alpha.pdf",
        page_number=1,
        section_heading="1. Scope",
        paragraph_number=1,
        chunking_strategy=ChunkingStrategy.SECTION_AWARE,
        original_text="Alpha policy applies to all full-time employees.",
        text="Alpha policy applies to all full-time employees.",
        token_estimate=10,
    )
    c2 = DocumentChunk(
        chunk_id="docB__section_aware__0001",
        document_id="docB",
        document_name="Beta.pdf",
        page_number=3,
        section_heading="4. Access",
        paragraph_number=2,
        chunking_strategy=ChunkingStrategy.SECTION_AWARE,
        original_text="Beta security mandates MFA for every administrator account.",
        text="Beta security mandates MFA for every administrator account.",
        token_estimate=11,
    )
    retrieved = [
        RetrievedChunk(chunk=c1, similarity_score=0.95, distance=0.05),
        RetrievedChunk(chunk=c1, similarity_score=0.95, distance=0.05),  # duplicate
        RetrievedChunk(chunk=c2, similarity_score=0.88, distance=0.12),
    ]

    builder = ContextBuilderService()
    res = builder.build_context(retrieved, max_context_tokens=500)

    assert res.duplicate_count == 1
    assert len(res.included_chunks) == 2
    assert res.document_count == 2
    assert "=== DOCUMENT START: Alpha.pdf" in res.context_text
    assert "=== DOCUMENT START: Beta.pdf" in res.context_text
    assert "chunk_id: docA__section_aware__0001" in res.context_text
    assert "page_number: 3" in res.context_text

    # Tight budget drops whole extra chunk cleanly rather than stripping metadata
    tight = builder.build_context(retrieved, max_context_tokens=45)
    assert len(tight.included_chunks) == 1
    assert tight.dropped_count == 1
    assert "paragraph_number: 1" in tight.context_text


def test_citation_manager_blocks_fabricated_citations_and_unsupported_answers() -> None:
    """CitationManager rejects altered page/paragraph/chunk IDs and enforces abstention."""
    real_chunk = DocumentChunk(
        chunk_id="doc1__section_aware__0001",
        document_id="doc1",
        document_name="LeavePolicy.pdf",
        page_number=4,
        section_heading="2.1 Sick Leave",
        paragraph_number=2,
        chunking_strategy=ChunkingStrategy.SECTION_AWARE,
        original_text="Employees accrue 10 paid sick days per year.",
        text="Employees accrue 10 paid sick days per year.",
        token_estimate=10,
    )
    retrieved = [RetrievedChunk(chunk=real_chunk, similarity_score=0.91, distance=0.09)]
    validator = CitationManagerService()

    # Case 1: Fabricated page number -> rejected -> unsupported answer abstains
    fabricated_page_output = LLMStructuredOutput(
        answer="Employees accrue 10 paid sick days per year.",
        citations=[
            LLMRawCitation(
                document_name="LeavePolicy.pdf",
                page_number=99,  # fabricated
                section="2.1 Sick Leave",
                paragraph_number=2,
                chunk_id="doc1__section_aware__0001",
                source_text="Employees accrue 10 paid sick days per year.",
            )
        ],
        confidence="high",
        found_in_documents=True,
    )
    res1 = validator.validate_response(fabricated_page_output, retrieved)
    assert res1.found_in_documents is False
    assert res1.answer == ABSTENTION_TEXT
    assert res1.citations == []
    assert res1.rejected_citation_count == 1

    # Case 2: Valid chunk_id & page/paragraph -> canonical source_text enforced
    valid_output = LLMStructuredOutput(
        answer="Employees accrue 10 paid sick days annually.",
        citations=[
            LLMRawCitation(
                document_name="LeavePolicy.pdf",
                page_number=4,
                section="2.1 Sick Leave",
                paragraph_number=2,
                chunk_id="doc1__section_aware__0001",
                source_text="paraphrased quote",
            )
        ],
        confidence="high",
        found_in_documents=True,
    )
    res2 = validator.validate_response(valid_output, retrieved)
    assert res2.found_in_documents is True
    assert len(res2.citations) == 1
    assert res2.citations[0].source_text == "Employees accrue 10 paid sick days per year."


def test_missing_api_key_raises_structured_error(tmp_path: Path) -> None:
    """Missing GEMINI_API_KEY raises MissingAPIKeyError (HTTP 503) when chunks are retrieved."""
    client, _ = _make_test_app(tmp_path, api_key="")
    pdf_path = _create_policy_pdf(
        tmp_path / "leave.pdf",
        [("1. Leave", "Employees receive 15 days of paid vacation each year.")],
    )
    with pdf_path.open("rb") as fh:
        up = client.post(
            "/api/documents/upload",
            files={"file": ("leave.pdf", fh, "application/pdf")},
        )
    assert up.status_code == 201

    chat_res = client.post(
        "/api/chat",
        json={"question": "How many paid vacation days do employees receive?"},
    )
    assert chat_res.status_code == 503
    assert chat_res.json()["error"]["code"] == "GEMINI_API_KEY_MISSING"

    with pytest.raises(MissingAPIKeyError):
        GeminiLLMService(Settings(gemini_api_key="")).generate_grounded_response(
            question="test", context_text="ctx"
        )


def test_empty_retrieval_returns_abstention_safely(tmp_path: Path) -> None:
    """Empty ChromaDB retrieval returns 'Not found in the provided documents.' cleanly."""
    client, _ = _make_test_app(tmp_path, api_key="")

    chat_res = client.post(
        "/api/chat",
        json={"question": "What is the parental leave policy?"},
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    assert data["answer"] == ABSTENTION_TEXT
    assert data["found_in_documents"] is False
    assert data["citations"] == []
    assert data["confidence"] == "none"


def test_end_to_end_multi_document_rag_multi_section_and_conversational_memory(
    tmp_path: Path,
) -> None:
    """Test multi-doc upload, answerable/multi-section/unanswerable Qs, citations, and scoped memory."""
    client, settings = _make_test_app(tmp_path, api_key="test-key")

    hr_pdf = _create_policy_pdf(
        tmp_path / "hr_handbook.pdf",
        [
            (
                "1.1 Core Working Hours",
                "Core collaboration hours are 10:00 AM to 4:00 PM local time Monday through Thursday.",
            ),
            (
                "1.2 Remote Stipend",
                "Remote staff receive an annual home-office stipend of $750 upon manager approval.",
            ),
        ],
    )
    sec_pdf = _create_policy_pdf(
        tmp_path / "security_policy.pdf",
        [
            (
                "2.1 Hardware Encryption",
                "All company laptops must enable full-disk encryption and auto-lock after 5 minutes.",
            )
        ],
    )

    with hr_pdf.open("rb") as f1:
        r1 = client.post(
            "/api/documents/upload",
            files={"file": ("hr_handbook.pdf", f1, "application/pdf")},
        )
    with sec_pdf.open("rb") as f2:
        r2 = client.post(
            "/api/documents/upload",
            files={"file": ("security_policy.pdf", f2, "application/pdf")},
        )
    assert r1.status_code == 201 and r2.status_code == 201
    hr_id = r1.json()["document"]["document_id"]
    sec_id = r2.json()["document"]["document_id"]

    # Check GET /api/documents/{id}/status
    status_res = client.get(f"/api/documents/{hr_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["vectors_in_store"] == 2

    # Inject deterministic LLM double verifying system prompt & citing retrieved passages
    def fake_handler(system_prompt: str, user_prompt: str) -> LLMStructuredOutput:
        assert "Answer ONLY using the provided document context." in system_prompt
        if "pension" in user_prompt.lower() and "USER QUESTION:\nWhat is the company pension match?" in user_prompt:
            return LLMStructuredOutput(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
            )

        # Parse [PASSAGE] chunk_ids, document_names, pages, sections, paragraph_numbers present in context
        import re

        blocks = re.findall(
            r"chunk_id: ([^\n]+)\ndocument_name: ([^\n]+)\npage_number: (\d+)\nsection_heading: ([^\n]+)\nparagraph_number: (\d+)\nsource_text:\n([^\n]+)",
            user_prompt,
        )
        cits = [
            LLMRawCitation(
                chunk_id=cid,
                document_name=dname,
                page_number=int(pg),
                section=sec,
                paragraph_number=int(pnum),
                source_text=stxt,
            )
            for (cid, dname, pg, sec, pnum, stxt) in blocks
        ]
        if "core collaboration hours" in user_prompt.lower() and "remote" in user_prompt.lower():
            return LLMStructuredOutput(
                answer="Core hours are 10:00 AM to 4:00 PM Monday through Thursday, and remote staff receive a $750 stipend.",
                citations=cits[:2],
                confidence="high",
                found_in_documents=True,
            )
        if cits:
            return LLMStructuredOutput(
                answer=f"Based on the policy: {blocks[0][5]}",
                citations=[cits[0]],
                confidence="high",
                found_in_documents=True,
            )
        return LLMStructuredOutput(
            answer=ABSTENTION_TEXT,
            citations=[],
            confidence="none",
            found_in_documents=False,
        )

    fake_client = FakeLLMClient(fake_handler)
    service = AnswerGeneratorService(
        settings=settings,
        llm_service=GeminiLLMService(settings=settings, client=fake_client),
        memory_service=ConversationMemoryService(settings=settings),
    )
    client.app.dependency_overrides[get_answer_generator] = lambda: service

    # 1. Multi-section answerable question scoped to HR handbook
    q1 = client.post(
        "/api/chat",
        json={
            "session_id": "s-100",
            "document_ids": [hr_id],
            "question": "What are the core collaboration hours and remote office stipend?",
            "top_k": 5,
            "retrieval_mode": "hybrid",
        },
    )
    assert q1.status_code == 200
    d1 = q1.json()
    assert d1["found_in_documents"] is True
    assert len(d1["citations"]) == 2
    assert {c["page_number"] for c in d1["citations"]} == {1, 2}

    # 2. Follow-up question using document-scoped conversational memory
    q2 = client.post(
        "/api/chat",
        json={
            "session_id": "s-100",
            "document_ids": [hr_id],
            "question": "Who must approve it?",
            "top_k": 3,
        },
    )
    assert q2.status_code == 200
    assert "CONVERSATION HISTORY" in fake_client.calls[-1]["user_prompt"]
    assert "core collaboration hours" in fake_client.calls[-1]["user_prompt"].lower()

    # 3. Switching document_ids within same session_id isolates memory!
    q3 = client.post(
        "/api/chat",
        json={
            "session_id": "s-100",
            "document_ids": [sec_id],
            "question": "How long before laptops auto-lock?",
            "top_k": 3,
        },
    )
    assert q3.status_code == 200
    d3 = q3.json()
    assert d3["found_in_documents"] is True
    assert d3["citations"][0]["document_name"] == "security_policy.pdf"
    # Memory from HR scope did NOT leak into security scope
    assert "CONVERSATION HISTORY" not in fake_client.calls[-1]["user_prompt"]

    # 4. Unanswerable question
    q4 = client.post(
        "/api/chat",
        json={
            "session_id": "s-100",
            "document_ids": [hr_id],
            "question": "What is the company pension match?",
            "top_k": 3,
        },
    )
    assert q4.status_code == 200
    d4 = q4.json()
    assert d4["answer"] == ABSTENTION_TEXT
    assert d4["found_in_documents"] is False
    assert d4["citations"] == []
    assert POLICY_PILOT_SYSTEM_PROMPT.startswith("You are PolicyPilot")
