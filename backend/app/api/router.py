"""Top-level API v1 router aggregating all endpoint modules."""

from fastapi import APIRouter

from app.api.routes import documents, evaluation, health, query

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(documents.router)
api_router.include_router(query.router)
api_router.include_router(evaluation.router)
