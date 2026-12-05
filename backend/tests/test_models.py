"""Unit tests for Pydantic models, config parsing, relevance judgment, and citation schema."""

from app.core.config import Settings
from app.models.document import ChunkingStrategy, DocumentChunk
from app.models.evaluation import EvaluationQuestion, QuestionType
from app.models.query import Citation, QueryRequest
from app.services.evaluator import is_chunk_relevant


def test_settings_cors_parsing(monkeypatch) -> None:
    """Comma-separated CORS_ORIGINS from kwargs and OS env parses cleanly into a list."""
    settings = Settings(cors_origins="http://localhost:5173, https://example.com")
    assert settings.cors_origins == ["http://localhost:5173", "https://example.com"]

    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://policypilot-eight.vercel.app,https://policypilot-aditisingh60s-projects.vercel.app",
    )
    env_settings = Settings()
    assert env_settings.cors_origins == [
        "https://policypilot-eight.vercel.app",
        "https://policypilot-aditisingh60s-projects.vercel.app",
    ]


def test_settings_gemini_placeholder_detection() -> None:
    """Placeholder Gemini key is treated as unconfigured."""
    settings = Settings(gemini_api_key="your-gemini-api-key-here")
    assert settings.is_gemini_configured is False


def test_query_and_citation_models() -> None:
    """QueryRequest and Citation enforce valid boundaries and synchronize aliases."""
    req = QueryRequest(question="What is risk tolerance?", top_k=4)
    assert req.top_k == 4

    citation = Citation(
        document_id="NIST.AI.100-1",
        document_name="NIST.AI.100-1.pdf",
        page_number=12,
        section="1.2.2 Risk Tolerance",
        paragraph_number=3,
        chunk_id="NIST.AI.100-1__section_aware__0008",
        source_text="Where established guidelines do not exist, organizations should define reasonable risk tolerance.",
        relevance_score=0.92,
    )
    assert citation.page_number == 12
    assert citation.paragraph == citation.source_text
    assert citation.paragraph_index == 2


def test_benchmark_relevance_judgment_verifies_page_and_paragraph() -> None:
    """Relevance check requires both page alignment and verified source paragraph content."""
    question = EvaluationQuestion(
        question_id="Q12",
        question="What should an organization do when guidelines do not exist?",
        expected_answer="Define reasonable risk tolerance.",
        expected_source_page=12,
        expected_section="1.2.2 Risk Tolerance",
        relevant_source_paragraph="Where established guidelines do not exist, organizations should define reasonable risk tolerance.",
        question_type=QuestionType.CONDITIONAL_EXCEPTION,
    )
    matching_chunk = DocumentChunk(
        chunk_id="c1",
        document_id="doc",
        document_name="doc.pdf",
        page_number=12,
        section_heading="1.2.2 Risk Tolerance",
        paragraph_number=3,
        chunking_strategy=ChunkingStrategy.SECTION_AWARE,
        original_text="Within sectors, risk management may depend on existing guidelines. Where established guidelines do not exist, organizations should define reasonable risk tolerance.",
        text="...",
        token_estimate=30,
    )
    wrong_page_chunk = matching_chunk.model_copy(update={"page_number": 30})
    wrong_text_chunk = matching_chunk.model_copy(
        update={"original_text": "Risk tolerance relates to organizational objectives in general."}
    )

    assert is_chunk_relevant(matching_chunk, question) is True
    assert is_chunk_relevant(wrong_page_chunk, question) is False
    assert is_chunk_relevant(wrong_text_chunk, question) is False
