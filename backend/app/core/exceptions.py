"""Custom domain exceptions and FastAPI exception handlers."""

from typing import Any, Dict, Optional

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger("exceptions")


class PolicyPilotError(Exception):
    """Base exception for all PolicyPilot domain errors."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code: str = "INTERNAL_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}


class StageNotImplementedError(PolicyPilotError):
    """Raised when a Stage 2 RAG pipeline endpoint or service is invoked in Stage 1."""

    def __init__(self, feature: str) -> None:
        super().__init__(
            message=(
                f"{feature} is scheduled for Stage 2 (RAG pipeline implementation). "
                "The Stage 1 foundation and interfaces are ready."
            ),
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            error_code="STAGE_2_NOT_IMPLEMENTED",
            details={"feature": feature, "stage": "stage_1_foundation"},
        )


class ResourceNotFoundError(PolicyPilotError):
    """Raised when a requested document or evaluation asset does not exist."""

    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} '{identifier}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RESOURCE_NOT_FOUND",
            details={"resource": resource, "identifier": identifier},
        )


class ValidationDomainError(PolicyPilotError):
    """Raised when domain-level validation fails (e.g., invalid PDF or parameters)."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        error_code: str = "DOMAIN_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code=error_code,
            details=details,
        )


class ScannedPDFError(ValidationDomainError):
    """Raised when an uploaded PDF contains images only and requires OCR."""

    def __init__(self, filename: str, total_pages: int) -> None:
        super().__init__(
            message=(
                f"'{filename}' appears to be a scanned or image-only PDF "
                f"({total_pages} page(s) with no selectable text). "
                "OCR processing is required before PolicyPilot can ingest this file."
            ),
            error_code="OCR_REQUIRED",
            details={
                "filename": filename,
                "total_pages": total_pages,
                "ocr_required": True,
            },
        )


class MissingAPIKeyError(PolicyPilotError):
    """Raised when GEMINI_API_KEY is missing or left at its placeholder value."""

    def __init__(self) -> None:
        super().__init__(
            message=(
                "GEMINI_API_KEY is not configured. Set a valid Gemini API key in "
                "your environment or .env file to generate policy answers."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="GEMINI_API_KEY_MISSING",
            details={"env_var": "GEMINI_API_KEY"},
        )


class DuplicateDocumentError(PolicyPilotError):
    """Raised when an identical PDF file has already been uploaded and indexed."""

    def __init__(self, filename: str, existing_document_id: str) -> None:
        super().__init__(
            message=(
                f"Document '{filename}' is already indexed as '{existing_document_id}'. "
                "Delete the existing document first or upload a different file/strategy."
            ),
            status_code=status.HTTP_409_CONFLICT,
            error_code="DUPLICATE_DOCUMENT",
            details={
                "filename": filename,
                "existing_document_id": existing_document_id,
            },
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Register structured JSON exception handlers on the FastAPI instance."""

    @app.exception_handler(PolicyPilotError)
    async def handle_policypilot_error(
        request: Request, exc: PolicyPilotError
    ) -> JSONResponse:
        logger.warning(
            "Domain error on %s %s [%s]: %s",
            request.method,
            request.url.path,
            exc.error_code,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error on %s %s: %s",
            request.method,
            request.url.path,
            str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected server error occurred.",
                    "details": {},
                }
            },
        )
