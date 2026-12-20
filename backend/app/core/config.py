"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    """Typed application settings populated from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    app_name: str = Field(
        default="PolicyPilot – AI-Powered Policy Intelligence System"
    )
    app_version: str = Field(default="0.1.0")
    local_demo: bool = False
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    requests_per_minute: int = Field(default=120, ge=1)
    queries_per_minute: int = Field(default=15, ge=1)
    uploads_per_minute: int = Field(default=5, ge=1)
    environment: str = Field(default="development")
    debug: bool = Field(default=True)
    api_v1_prefix: str = Field(default="/api/v1")

    # Server & CORS
    backend_host: str = Field(default="0.0.0.0")
    backend_port: int = Field(default=8000, ge=1, le=65535)
    frontend_url: str = Field(default="")
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # LLM & Embedding configuration (Stage 2)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    embedding_model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2"
    )
    embedding_backend: str = Field(default="auto")

    # Vector store & file paths
    chroma_persist_directory: str = Field(
        default=str(BACKEND_ROOT / "data" / "chroma")
    )
    chroma_collection_name: str = Field(default="policypilot_documents")
    data_directory: str = Field(default=str(BACKEND_ROOT / "data"))
    upload_directory: str = Field(default=str(BACKEND_ROOT / "data" / "uploads"))
    evaluation_dataset_path: str = Field(
        default=str(BACKEND_ROOT / "evaluation" / "questions.json")
    )

    # Pipeline tuning defaults
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)
    default_chunk_size: int = Field(default=500, ge=100, le=4000)
    default_chunk_overlap: int = Field(default=75, ge=0, le=1000)
    default_top_k: int = Field(default=5, ge=1, le=20)
    max_context_tokens: int = Field(default=3500, ge=500, le=32000)
    max_history_turns: int = Field(default=6, ge=1, le=20)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        """Support comma-separated origins string, JSON list string, or list of strings."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except Exception:
                    pass
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:5173"]

    @property
    def resolved_cors_origins(self) -> List[str]:
        """Combine explicit CORS_ORIGINS with FRONTEND_URL (stripped of trailing slash)."""
        origins = [origin.rstrip("/") for origin in self.cors_origins if origin.strip()]
        if self.frontend_url.strip():
            fe = self.frontend_url.strip().rstrip("/")
            if fe not in origins:
                origins.append(fe)
        return origins

    @property
    def is_gemini_configured(self) -> bool:
        """Return True if a non-placeholder Gemini API key is set."""
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your-gemini-api-key-here"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
