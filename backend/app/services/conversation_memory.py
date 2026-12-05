"""Document-scoped conversational memory service for PolicyPilot chat."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.services.llm_service import ConversationTurnSnippet
from app.utils.file_utils import ensure_directory

_FOLLOWUP_HINT_RE = re.compile(
    r"\b(it|its|they|them|their|this|that|these|those|such|above|same|exception|exceptions|more|clarify)\b",
    re.IGNORECASE,
)


class StoredConversationTurn(BaseModel):
    """Single persisted conversational turn scoped to a session and document set."""

    role: Literal["user", "assistant"]
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationMemoryService:
    """Maintains persistent, document-scoped conversation histories per session_id."""

    _lock = Lock()

    def __init__(
        self,
        settings: Settings | None = None,
        storage_path: Optional[Path] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.storage_path = storage_path or (
            Path(self.settings.data_directory) / "conversation_sessions.json"
        )

    @staticmethod
    def make_scope_key(session_id: str, document_ids: Optional[List[str]]) -> str:
        """Create an isolated key combining session_id and sorted document_ids."""
        if not document_ids:
            scope = "__all__"
        else:
            scope = ",".join(sorted({d.strip() for d in document_ids if d.strip()}))
        return f"{session_id}::{scope}"

    def _read_store(self) -> Dict[str, List[dict]]:
        if not self.storage_path.exists():
            return {}
        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_store(self, payload: Dict[str, List[dict]]) -> None:
        ensure_directory(self.storage_path.parent)
        self.storage_path.write_text(
            json.dumps(payload, indent=2, default=str),
            encoding="utf-8",
        )

    def get_history(
        self,
        session_id: Optional[str],
        document_ids: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> List[ConversationTurnSnippet]:
        """Return recent turns strictly matching (session_id, document_ids)."""
        if not session_id:
            return []
        key = self.make_scope_key(session_id, document_ids)
        max_turns = limit or (self.settings.max_history_turns * 2)

        with self._lock:
            store = self._read_store()
            raw_turns = store.get(key, [])[-max_turns:]

        return [
            ConversationTurnSnippet(role=t["role"], content=t["content"])
            for t in raw_turns
            if t.get("role") in ("user", "assistant") and t.get("content")
        ]

    def append_exchange(
        self,
        session_id: str,
        document_ids: Optional[List[str]],
        user_question: str,
        assistant_answer: str,
    ) -> None:
        """Append a user/assistant exchange to the document-scoped session history."""
        key = self.make_scope_key(session_id, document_ids)
        max_stored = self.settings.max_history_turns * 4

        user_turn = StoredConversationTurn(role="user", content=user_question)
        assistant_turn = StoredConversationTurn(role="assistant", content=assistant_answer)

        with self._lock:
            store = self._read_store()
            turns = store.get(key, [])
            turns.append(user_turn.model_dump(mode="json"))
            turns.append(assistant_turn.model_dump(mode="json"))
            store[key] = turns[-max_stored:]
            self._write_store(store)

    def clear_session(
        self,
        session_id: str,
        document_ids: Optional[List[str]] = None,
    ) -> None:
        """Delete history for a specific document-scoped session (or all scopes of session)."""
        with self._lock:
            store = self._read_store()
            if document_ids is not None:
                store.pop(self.make_scope_key(session_id, document_ids), None)
            else:
                prefix = f"{session_id}::"
                for k in list(store.keys()):
                    if k.startswith(prefix):
                        store.pop(k, None)
            self._write_store(store)

    def list_sessions(self) -> List[dict]:
        """Summarize persisted chat sessions with scope, turn count, and last message."""
        with self._lock:
            store = self._read_store()

        summaries: List[dict] = []
        for scope_key, raw_turns in store.items():
            if not raw_turns:
                continue
            session_id, _, scope = scope_key.partition("::")
            doc_ids = [] if scope == "__all__" else [d for d in scope.split(",") if d]
            first_user = next(
                (t.get("content", "") for t in raw_turns if t.get("role") == "user"),
                "",
            )
            last_turn = raw_turns[-1]
            summaries.append(
                {
                    "session_id": session_id,
                    "document_ids": doc_ids,
                    "turn_count": len(raw_turns),
                    "title": (first_user[:72] + "...") if len(first_user) > 72 else first_user,
                    "updated_at": last_turn.get("timestamp"),
                    "turns": raw_turns,
                }
            )
        summaries.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return summaries

    @staticmethod
    def contextualize_retrieval_query(
        question: str,
        history: List[ConversationTurnSnippet],
    ) -> str:
        """Expand ambiguous follow-up questions with recent user topic for better retrieval."""
        if not history:
            return question
        cleaned = question.strip()
        words = cleaned.split()
        needs_context = len(words) <= 9 or bool(_FOLLOWUP_HINT_RE.search(cleaned))
        if not needs_context:
            return cleaned

        last_user_turns = [t.content for t in history if t.role == "user"]
        if not last_user_turns:
            return cleaned
        previous_topic = last_user_turns[-1].strip()
        if previous_topic.lower() == cleaned.lower():
            return cleaned
        return f"{previous_topic} {cleaned}"
