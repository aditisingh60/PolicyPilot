"""End-to-end RAG orchestrator connecting retrieval, memory, context, Gemini, and citations."""

import time
import uuid
from typing import List, Optional

from app.core.config import Settings, get_settings
from app.models.document import ChunkingStrategy
from app.models.query import ChatRequest, ChatResponse, QueryRequest, QueryResponse, RetrievalMode
from app.services.citation_manager import ABSTENTION_TEXT, CitationManagerService
from app.services.context_builder import ContextBuilderService
from app.services.conversation_memory import ConversationMemoryService
from app.services.llm_service import GeminiLLMService
from app.services.retriever import RetrieverService


class AnswerGeneratorService:
    """Orchestrates document-grounded RAG answers with strict citation validation."""

    def __init__(
        self,
        settings: Settings | None = None,
        retriever: Optional[RetrieverService] = None,
        context_builder: Optional[ContextBuilderService] = None,
        llm_service: Optional[GeminiLLMService] = None,
        citation_manager: Optional[CitationManagerService] = None,
        memory_service: Optional[ConversationMemoryService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or RetrieverService(self.settings)
        self.context_builder = context_builder or ContextBuilderService(self.settings)
        self.llm_service = llm_service or GeminiLLMService(self.settings)
        self.citation_manager = citation_manager or CitationManagerService()
        self.memory_service = memory_service or ConversationMemoryService(self.settings)

    def chat(
        self,
        request: ChatRequest,
        collection_name: Optional[str] = None,
    ) -> ChatResponse:
        """Execute conversational document-scoped RAG and persist the exchange."""
        started = time.perf_counter()
        session_id = (request.session_id or "").strip() or f"sess-{uuid.uuid4().hex[:10]}"

        history = self.memory_service.get_history(
            session_id=session_id,
            document_ids=request.document_ids,
        )
        retrieval_query = self.memory_service.contextualize_retrieval_query(
            question=request.question,
            history=history,
        )

        retrieved_chunks = self.retriever.retrieve(
            query=retrieval_query,
            top_k=request.top_k,
            document_ids=request.document_ids,
            chunking_strategy=request.chunking_strategy,
            mode=request.retrieval_mode,
            section_filter=request.section_filter,
            page_numbers=request.page_numbers,
            collection_name=collection_name,
        )

        # Short-circuit safely on empty retrieval without calling Gemini
        if not retrieved_chunks:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            self.memory_service.append_exchange(
                session_id=session_id,
                document_ids=request.document_ids,
                user_question=request.question,
                assistant_answer=ABSTENTION_TEXT,
            )
            return ChatResponse(
                answer=ABSTENTION_TEXT,
                citations=[],
                confidence="none",
                found_in_documents=False,
                session_id=session_id,
                question=request.question,
                retrieval_mode=request.retrieval_mode,
                chunking_strategy=request.chunking_strategy,
                model=self.llm_service.model_name,
                latency_ms=latency_ms,
            )

        context_result = self.context_builder.build_context(retrieved_chunks)
        llm_output = self.llm_service.generate_grounded_response(
            question=request.question,
            context_text=context_result.context_text,
            history=history,
        )
        validated = self.citation_manager.validate_response(
            llm_output=llm_output,
            retrieved_chunks=context_result.included_chunks,
        )

        self.memory_service.append_exchange(
            session_id=session_id,
            document_ids=request.document_ids,
            user_question=request.question,
            assistant_answer=validated.answer,
            citations=validated.citations,
        )

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return ChatResponse(
            answer=validated.answer,
            citations=validated.citations,
            confidence=validated.confidence,
            found_in_documents=validated.found_in_documents,
            session_id=session_id,
            question=request.question,
            retrieval_mode=request.retrieval_mode,
            chunking_strategy=request.chunking_strategy,
            model=self.llm_service.model_name,
            latency_ms=latency_ms,
        )

    def generate_answer(
        self,
        request: QueryRequest,
        collection_name: Optional[str] = None,
    ) -> QueryResponse:
        """Stateless single-turn RAG execution over indexed policy documents."""
        started = time.perf_counter()
        retrieved_chunks = self.retriever.retrieve(
            query=request.question,
            top_k=request.top_k,
            document_ids=request.document_ids,
            chunking_strategy=request.chunking_strategy,
            mode=request.retrieval_mode,
            section_filter=request.section_filter,
            page_numbers=request.page_numbers,
            collection_name=collection_name,
        )

        if not retrieved_chunks:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return QueryResponse(
                question=request.question,
                answer=ABSTENTION_TEXT,
                found_in_documents=False,
                grounded=False,
                confidence="none",
                citations=[],
                retrieval_mode=request.retrieval_mode,
                chunking_strategy=request.chunking_strategy,
                model=self.llm_service.model_name,
                latency_ms=latency_ms,
            )

        context_result = self.context_builder.build_context(retrieved_chunks)
        llm_output = self.llm_service.generate_grounded_response(
            question=request.question,
            context_text=context_result.context_text,
            history=[],
        )
        validated = self.citation_manager.validate_response(
            llm_output=llm_output,
            retrieved_chunks=context_result.included_chunks,
        )

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return QueryResponse(
            question=request.question,
            answer=validated.answer,
            found_in_documents=validated.found_in_documents,
            grounded=validated.found_in_documents,
            confidence=validated.confidence,
            citations=validated.citations,
            retrieval_mode=request.retrieval_mode,
            chunking_strategy=request.chunking_strategy,
            model=self.llm_service.model_name,
            latency_ms=latency_ms,
        )
