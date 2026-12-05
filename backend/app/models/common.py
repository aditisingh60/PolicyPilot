"""Common API schemas including health checks and structured error models."""

from datetime import datetime
from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field


class ModuleStatus(BaseModel):
    """Readiness status for an individual backend pipeline module."""

    name: str = Field(..., description="Module identifier.")
    status: Literal["ready", "stage_2_scaffolded", "misconfigured"] = Field(
        ..., description="Current readiness state of the module."
    )
    description: str = Field(..., description="Brief summary of module responsibility.")


class HealthResponse(BaseModel):
    """Response model for the FastAPI health and readiness endpoint."""

    status: Literal["ok", "degraded"] = Field(
        ..., description="Overall backend health status."
    )
    app_name: str = Field(..., description="Application display name.")
    version: str = Field(..., description="Semantic version of the backend API.")
    environment: str = Field(..., description="Active runtime environment.")
    stage: str = Field(
        default="stage_1_foundation",
        description="Current engineering stage of PolicyPilot.",
    )
    timestamp: datetime = Field(..., description="UTC timestamp of the health check.")
    gemini_configured: bool = Field(
        ..., description="Whether a Gemini API key is configured in the environment."
    )
    evaluation_dataset_loaded: bool = Field(
        ..., description="Whether the Stage 1 evaluation dataset is present and valid."
    )
    evaluation_question_count: int = Field(
        ..., ge=0, description="Number of verified evaluation questions loaded."
    )
    modules: List[ModuleStatus] = Field(
        default_factory=list,
        description="Status breakdown of backend RAG pipeline modules.",
    )


class ApiErrorDetail(BaseModel):
    """Structured error body returned by custom exception handlers."""

    code: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class ApiErrorResponse(BaseModel):
    """Top-level error envelope."""

    error: ApiErrorDetail
