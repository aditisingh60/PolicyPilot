"""Verify Supabase sessions before parsing uploads. One worker per persistent disk."""
import time
from collections import OrderedDict
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import Settings


class MinuteLimits:
    """Bounded fixed windows, mutated only on the ASGI event loop."""

    def __init__(self):
        self.windows = OrderedDict()

    def allow(self, key, limit):
        now = time.monotonic()
        while self.windows and next(iter(self.windows.values()))[0] <= now:
            self.windows.popitem(last=False)
        if key not in self.windows:
            if len(self.windows) >= 20000:
                return False
            self.windows[key] = [now + 60, 0]
        window = self.windows[key]
        window[1] += 1
        return window[1] <= limit


def requires_login(settings):
    return (not settings.local_demo or settings.environment.lower() != "development" or
            bool(settings.supabase_url or settings.supabase_publishable_key))


def configured(settings):
    return bool(settings.supabase_url.startswith("https://") and
                settings.supabase_publishable_key.strip())


def error(status, code, message):
    headers = {"Cache-Control": "no-store"}
    if status == 429:
        headers["Retry-After"] = "60"
    return JSONResponse({"error": {"code": code, "message": message}},
                        status_code=status, headers=headers)


async def verify(settings, token):
    async with httpx.AsyncClient(timeout=8) as client:
        result = await client.get(settings.supabase_url.rstrip("/") + "/auth/v1/user",
                                  headers={"apikey": settings.supabase_publishable_key,
                                           "Authorization": "Bearer " + token})
    if result.status_code in (401, 403):
        return None
    result.raise_for_status()
    user = result.json()
    if user.get("is_anonymous") or "google" not in user.get("app_metadata", {}).get("providers", []):
        return None
    return UUID(user["id"])


def scoped(settings, owner):
    root = Path(settings.data_directory) / "users" / owner.hex
    return settings.model_copy(update={
        "data_directory": str(root),
        "upload_directory": str(Path(settings.upload_directory) / owner.hex),
        "chroma_collection_name": "private_" + owner.hex,
    })


def workspace(request: Request) -> Settings:
    return request.state.workspace


def install_privacy(app, settings):
    limits = MinuteLimits()
    prefixes = {"/api", settings.api_v1_prefix}
    public = {p + suffix for p in prefixes for suffix in ("/health", "/ready")}
    public.update({"/", "/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"})

    @app.middleware("http")
    async def privacy(request: Request, call_next):
        path = request.url.path
        ip = request.client.host if request.client else "unknown"
        if path in public:
            if path.endswith("/ready") and not limits.allow(("probe", ip), 60):
                return error(429, "RATE_LIMIT", "Too many readiness checks.")
            return await call_next(request)

        if request.method == "POST" and path.rstrip("/").endswith("/upload"):
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 12:
                return error(411, "LENGTH_REQUIRED", "Provide a file size.")
            if int(length) > (settings.max_upload_size_mb + 1) * 1024 * 1024:
                return error(413, "FILE_TOO_LARGE", "PDF exceeds the upload limit.")

        identity = ip
        request.state.workspace = settings
        if requires_login(settings):
            if not configured(settings):
                return error(503, "AUTH_CONFIG", "Supabase authentication is not configured.")
            if not limits.allow(("ip", ip), 300):
                return error(429, "RATE_LIMIT", "Please retry in one minute.")
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not token.strip():
                return error(401, "LOGIN_REQUIRED", "Sign in with Google.")
            try:
                owner = await verify(settings, token)
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return error(503, "AUTH_UNAVAILABLE", "Unable to verify your session.")
            if owner is None:
                return error(401, "SESSION_INVALID", "Sign in again with Google.")
            identity = str(owner)
            request.state.user_id = identity
            request.state.workspace = scoped(settings, owner)

        if not limits.allow(("api", identity), settings.requests_per_minute):
            return error(429, "RATE_LIMIT", "API limit reached. Retry in one minute.")
        if request.method == "POST":
            path = path.rstrip("/")
            if path.endswith(("/chat", "/query")):
                category, cap = "generation", settings.queries_per_minute
            elif path.endswith(("/upload", "/index")) or "/evaluation/" in path:
                category, cap = "ingest", settings.uploads_per_minute
            else:
                category, cap = "search", 40
            if not limits.allow((category, identity), cap):
                return error(429, "RATE_LIMIT", "Please retry in one minute.")
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response
