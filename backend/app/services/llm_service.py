"""Dedicated Gemini API LLM service enforcing strict policy grounding and JSON output."""

import json
import re
from typing import List, Literal, Optional, Protocol

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.exceptions import MissingAPIKeyError, PolicyPilotError
from app.core.logging import get_logger

logger = get_logger("llm_service")

POLICY_PILOT_SYSTEM_PROMPT = """You are PolicyPilot, a policy document assistant.

Answer ONLY using the provided document context.

Never use outside knowledge to fill gaps.

If the answer is not supported by the provided documents, respond:
'Not found in the provided documents.'

Do not invent policies, rules, numbers, dates, sections or citations.

Every factual claim must be supported by one or more retrieved passages.

When multiple passages are needed, combine them carefully and cite each relevant source.

If the source is ambiguous or contradictory, explicitly state that."""


class LLMRawCitation(BaseModel):
    """Structured citation returned directly by Gemini prior to backend verification."""

    document_name: str
    page_number: int
    section: str
    paragraph_number: int
    chunk_id: str
    source_text: str


class LLMStructuredOutput(BaseModel):
    """Structured JSON schema enforced on Gemini responses."""

    answer: str
    citations: List[LLMRawCitation] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low", "none"] = "high"
    found_in_documents: bool = True


class ConversationTurnSnippet(BaseModel):
    """Compact representation of a prior turn passed for pronoun/follow-up resolution."""

    role: Literal["user", "assistant"]
    content: str


class LLMClientProtocol(Protocol):
    """Protocol allowing clean dependency injection of Gemini or test doubles."""

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        model_name: str,
    ) -> LLMStructuredOutput:
        """Generate a structured response conforming to LLMStructuredOutput."""
        ...


class _GoogleGenAIClientWrapper:
    """Thin wrapper over google-genai Client producing schema-validated JSON output."""

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(api_key=api_key)

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        model_name: str,
    ) -> LLMStructuredOutput:
        response = self._client.models.generate_content(
            model=model_name,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=LLMStructuredOutput,
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise PolicyPilotError(
                "Gemini API returned an empty response.",
                error_code="LLM_EMPTY_RESPONSE",
            )
        return _parse_structured_json(raw_text)


def _parse_structured_json(raw_text: str) -> LLMStructuredOutput:
    """Parse raw JSON (handling optional markdown code fences) into LLMStructuredOutput."""
    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        payload = json.loads(cleaned)
        return LLMStructuredOutput.model_validate(payload)
    except Exception as exc:
        raise PolicyPilotError(
            "Gemini returned an invalid answer format.",
            error_code="LLM_INVALID_JSON",
        ) from exc


class GeminiLLMService:
    """Service managing Gemini API calls with strict prompt and key validation."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: Optional[LLMClientProtocol] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.gemini_model
        self._injected_client = client

    def _get_client(self) -> LLMClientProtocol:
        if self._injected_client is not None:
            return self._injected_client
        if not self.settings.is_gemini_configured:
            raise MissingAPIKeyError()
        return _GoogleGenAIClientWrapper(api_key=self.settings.gemini_api_key.strip())

    def generate_grounded_response(
        self,
        question: str,
        context_text: str,
        history: Optional[List[ConversationTurnSnippet]] = None,
    ) -> LLMStructuredOutput:
        """Call Gemini with the PolicyPilot system prompt and structured output schema."""
        client = self._get_client()
        user_prompt = self.build_user_prompt(
            question=question,
            context_text=context_text,
            history=history or [],
        )
        try:
            return client.generate_structured(
                system_prompt=POLICY_PILOT_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                model_name=self.model_name,
            )
        except PolicyPilotError:
            raise
        except Exception as exc:
            status = getattr(exc, "code", None)
            message = str(exc).lower()
            if status == 429:
                reason = "Gemini quota or rate limit reached. Check your Google AI Studio quota and billing, or retry later."
                code = "LLM_QUOTA"
            elif status in (401, 403) or "api_key_invalid" in message or "api key not valid" in message:
                reason = "Gemini rejected the API key or its permissions. Update GEMINI_API_KEY on Render and redeploy."
                code = "LLM_AUTH"
            elif status == 404:
                reason = "Gemini model is unavailable. Check GEMINI_MODEL on Render."
                code = "LLM_MODEL"
            else:
                reason = "Gemini could not generate an answer. Check Render logs and Gemini configuration."
                code = "LLM_GENERATION_ERROR"
            logger.warning("Gemini request failed (status %s, category %s)", status or "unknown", code)
            raise PolicyPilotError(reason, status_code=503, error_code=code,
                                   details={"model": self.model_name}) from exc

    @staticmethod
    def build_user_prompt(
        question: str,
        context_text: str,
        history: List[ConversationTurnSnippet],
    ) -> str:
        """Build the user prompt separating conversation context from document evidence."""
        sections: List[str] = []

        if history:
            history_lines = [
                "CONVERSATION HISTORY (Use ONLY to resolve follow-up references like 'it' or 'that rule'; "
                "NEVER treat prior conversation turns as factual policy evidence):"
            ]
            for turn in history:
                label = "User" if turn.role == "user" else "Assistant"
                history_lines.append(f"- {label}: {turn.content}")
            sections.append("\n".join(history_lines))

        sections.append(
            "PROVIDED DOCUMENT CONTEXT (Cite exact chunk_id, document_name, page_number, "
            "section, paragraph_number, and source_text from these passages ONLY):\n\n"
            f"{context_text}"
        )
        sections.append(f"USER QUESTION:\n{question}")
        sections.append(
            "Return valid JSON matching the required schema. For every citation, copy "
            "chunk_id, document_name, page_number, section, paragraph_number, and source_text "
            "strictly from the matching [PASSAGE] block above."
        )
        return "\n\n".join(sections)
