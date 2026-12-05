"""Persistent JSON metadata registry for uploaded and indexed policy documents."""

import json
from pathlib import Path
from typing import Dict, List, Optional

from app.core.config import Settings, get_settings
from app.models.document import DocumentMetadata
from app.utils.file_utils import ensure_directory


class DocumentRegistry:
    """Manages persistent document metadata in data/documents_registry.json."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.registry_path = Path(self.settings.data_directory) / "documents_registry.json"

    def _read_all(self) -> Dict[str, dict]:
        if not self.registry_path.exists():
            return {}
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_all(self, payload: Dict[str, dict]) -> None:
        ensure_directory(self.registry_path.parent)
        self.registry_path.write_text(
            json.dumps(payload, indent=2, default=str),
            encoding="utf-8",
        )

    def upsert(self, metadata: DocumentMetadata) -> DocumentMetadata:
        """Create or update a document record in the persistent registry."""
        records = self._read_all()
        records[metadata.document_id] = metadata.model_dump(mode="json")
        self._write_all(records)
        return metadata

    def get(self, document_id: str) -> Optional[DocumentMetadata]:
        """Fetch metadata for a single document_id if present."""
        records = self._read_all()
        raw = records.get(document_id)
        if not raw:
            return None
        return DocumentMetadata.model_validate(raw)

    def list_all(self) -> List[DocumentMetadata]:
        """Return all registered documents ordered by upload timestamp descending."""
        records = self._read_all()
        docs = [DocumentMetadata.model_validate(item) for item in records.values()]
        docs.sort(
            key=lambda d: d.uploaded_at.isoformat() if d.uploaded_at else "",
            reverse=True,
        )
        return docs

    def delete(self, document_id: str) -> Optional[DocumentMetadata]:
        """Remove a document record from the registry and return the deleted entry."""
        records = self._read_all()
        raw = records.pop(document_id, None)
        if raw is None:
            return None
        self._write_all(records)
        return DocumentMetadata.model_validate(raw)
