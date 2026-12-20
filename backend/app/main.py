"""FastAPI application entrypoint for PolicyPilot."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.privacy import install_privacy, requires_login
from app.core.logging import configure_logging
from app.utils.file_utils import ensure_directory


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize required data directories and structured logging on startup."""
    settings: Settings = app.state.settings
    logger = configure_logging(debug=settings.debug)
    ensure_directory(Path(settings.data_directory))
    ensure_directory(Path(settings.upload_directory))
    ensure_directory(Path(settings.chroma_persist_directory))
    logger.info(
        "Started %s v%s (%s)",
        settings.app_name,
        settings.app_version,
        settings.environment,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory creating a configured FastAPI instance."""
    resolved_settings = settings or get_settings()

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug and not requires_login(resolved_settings),
        description=(
            "Retrieval-Augmented Generation API for strict policy intelligence "
            "with page, section, and paragraph citations."
        ),
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings

    application.dependency_overrides[get_settings] = lambda: resolved_settings
    install_privacy(application, resolved_settings)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.resolved_cors_origins,
        allow_origin_regex=None if requires_login(resolved_settings) else r"^https://policypilot(-[a-z0-9-]+)?\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=resolved_settings.api_v1_prefix)
    # Also expose canonical /api routes (e.g., /api/chat, /api/documents/upload, /api/health)
    if resolved_settings.api_v1_prefix != "/api":
        application.include_router(api_router, prefix="/api")

    @application.get("/", tags=["Root"])
    def root() -> dict[str, str]:
        """Root metadata endpoint pointing callers to health and OpenAPI docs."""
        return {
            "service": resolved_settings.app_name,
            "version": resolved_settings.app_version,
            "health": f"{resolved_settings.api_v1_prefix}/health",
            "docs": "/docs",
        }

    return application


app = create_app()
