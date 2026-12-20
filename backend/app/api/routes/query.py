"""Policy RAG query, conversational chat, and session history endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings
from app.core.privacy import workspace
from app.models.query import ChatRequest, ChatResponse, QueryRequest, QueryResponse
from app.services.answer_generator import AnswerGeneratorService
from app.services.conversation_memory import ConversationMemoryService

router = APIRouter(tags=["RAG Chat & Query"])


def get_answer_generator(
    settings: Settings = Depends(workspace),
) -> AnswerGeneratorService:
    """FastAPI dependency providing the RAG AnswerGeneratorService."""
    return AnswerGeneratorService(settings=settings)


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Ask a conversational, document-scoped policy question with verified citations",
)
def chat_with_policies(
    request: ChatRequest,
    generator: AnswerGeneratorService = Depends(get_answer_generator),
) -> ChatResponse:
    """Execute document-scoped conversational RAG with strict citation validation."""
    return generator.chat(request)


@router.get(
    "/chat/sessions",
    summary="List persisted document-scoped chat sessions",
)
def list_chat_sessions(
    settings: Settings = Depends(workspace),
) -> List[dict]:
    """Return summarized conversation sessions stored in ConversationMemoryService."""
    return ConversationMemoryService(settings).list_sessions()


@router.delete(
    "/chat/sessions/{session_id}",
    summary="Clear conversation history for a chat session",
)
def clear_chat_session(
    session_id: str,
    document_ids: Optional[List[str]] = Query(default=None),
    settings: Settings = Depends(workspace),
) -> dict:
    """Clear turns for session_id (optionally scoped to document_ids)."""
    ConversationMemoryService(settings).clear_session(
        session_id=session_id,
        document_ids=document_ids,
    )
    return {"cleared": True, "session_id": session_id}


@router.post(
    "/query",
    response_model=QueryResponse,
    summary="Ask a single-turn natural-language question over indexed policy PDFs",
)
def query_policies(
    request: QueryRequest,
    generator: AnswerGeneratorService = Depends(get_answer_generator),
) -> QueryResponse:
    """Execute stateless RAG retrieval and Gemini synthesis with citation checks."""
    return generator.generate_answer(request)
