"""Citation verification engine preventing fabricated pages, paragraphs, or quotes."""

from dataclasses import dataclass
from typing import Dict, List, Literal, Set

from app.models.document import RetrievedChunk
from app.models.query import Citation
from app.services.llm_service import LLMRawCitation, LLMStructuredOutput

ABSTENTION_TEXT = "Not found in the provided documents."


@dataclass(frozen=True)
class ValidatedAnswerResult:
    """Verified answer and citation bundle after strict anti-hallucination checks."""

    answer: str
    citations: List[Citation]
    confidence: Literal["high", "medium", "low", "none"]
    found_in_documents: bool
    rejected_citation_count: int


class CitationManagerService:
    """Validates LLM-produced citations strictly against retrieved ChromaDB chunks."""

    def validate_response(
        self,
        llm_output: LLMStructuredOutput,
        retrieved_chunks: List[RetrievedChunk],
    ) -> ValidatedAnswerResult:
        """Verify every citation against actual retrieved chunks and enforce abstention rules."""
        if not retrieved_chunks:
            return ValidatedAnswerResult(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
                rejected_citation_count=len(llm_output.citations),
            )

        cleaned_answer = llm_output.answer.strip()
        if (
            not llm_output.found_in_documents
            or not cleaned_answer
            or cleaned_answer.lower() == ABSTENTION_TEXT.lower()
        ):
            return ValidatedAnswerResult(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
                rejected_citation_count=0,
            )

        chunk_by_id: Dict[str, RetrievedChunk] = {
            rc.chunk.chunk_id: rc for rc in retrieved_chunks
        }
        verified_citations: List[Citation] = []
        seen_chunk_ids: Set[str] = set()
        rejected_count = 0

        for raw_cit in llm_output.citations:
            validated = self._verify_single_citation(raw_cit, chunk_by_id)
            if validated is None:
                rejected_count += 1
                continue
            if validated.chunk_id in seen_chunk_ids:
                continue
            seen_chunk_ids.add(validated.chunk_id)
            verified_citations.append(validated)

        # Never permit a factual answer to pass without at least one verified citation
        if not verified_citations:
            return ValidatedAnswerResult(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
                rejected_citation_count=rejected_count,
            )

        confidence = llm_output.confidence
        if rejected_count > 0 and confidence == "high":
            confidence = "medium"

        return ValidatedAnswerResult(
            answer=cleaned_answer,
            citations=verified_citations,
            confidence=confidence,
            found_in_documents=True,
            rejected_citation_count=rejected_count,
        )

    def build_citations(
        self,
        llm_output: LLMStructuredOutput,
        retrieved_chunks: List[RetrievedChunk],
    ) -> List[Citation]:
        """Convenience method returning only the verified Citation objects."""
        return self.validate_response(llm_output, retrieved_chunks).citations

    @staticmethod
    def _verify_single_citation(
        raw: LLMRawCitation,
        chunk_by_id: Dict[str, RetrievedChunk],
    ) -> Citation | None:
        """Validate a raw LLM citation against authoritative retrieved chunk metadata."""
        matched = chunk_by_id.get(raw.chunk_id.strip())
        if matched is None:
            return None

        chunk = matched.chunk

        # Reject if the LLM altered or fabricated page_number or paragraph_number
        if int(raw.page_number) != int(chunk.page_number):
            return None
        if int(raw.paragraph_number) != int(chunk.paragraph_number):
            return None
        if raw.document_name.strip().lower() != chunk.document_name.strip().lower():
            return None

        # Always ground citation fields and source_text in the authoritative retrieved chunk
        return Citation(
            document_id=chunk.document_id,
            document_name=chunk.document_name,
            page_number=chunk.page_number,
            section=chunk.section_heading,
            paragraph_number=chunk.paragraph_number,
            chunk_id=chunk.chunk_id,
            source_text=chunk.original_text,
            relevance_score=matched.similarity_score,
        )
