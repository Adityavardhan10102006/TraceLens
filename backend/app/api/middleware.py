"""TraceLens API Middlewares.

Handles request ID tracking, latency measurement, payload limits,
CSRF origin validation, and security headers.
"""

from __future__ import annotations

import time
import uuid
from typing import Callable
from urllib.parse import urlparse

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.deps import SESSION_COOKIE_NAME
from app.core.config import get_settings
from app.core.logging import request_id_ctx_var, set_current_request_id

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _normalize_origin(value: str) -> str:
    parsed = urlparse(value.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


class RequestTrackingMiddleware(BaseHTTPMiddleware):
    """Binds request ID to context, enforces request guards, measures latency, and injects headers."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Extract existing X-Request-ID or generate new UUID4
        request_id = request.headers.get("X-Request-ID")
        if not request_id or not request_id.strip():
            request_id = str(uuid.uuid4())

        # Set in contextvar for loggers and error handlers
        token = set_current_request_id(request_id)
        start_time = time.perf_counter()
        settings = get_settings()

        try:
            # 1. Ingestion payload size limit check
            if request.url.path.startswith("/api/v1/ingest"):
                max_bytes = settings.ingestion_max_body_bytes
                content_length = request.headers.get("Content-Length")
                if content_length is not None:
                    try:
                        if int(content_length) > max_bytes:
                            return self._error_response(
                                status_code=413,
                                code="PAYLOAD_TOO_LARGE",
                                message=f"Ingestion payload exceeds maximum allowed size of {max_bytes} bytes.",
                                request_id=request_id,
                            )
                    except ValueError:
                        return self._error_response(
                            status_code=400,
                            code="VALIDATION_ERROR",
                            message="Invalid Content-Length header.",
                            request_id=request_id,
                        )
                elif request.method in _STATE_CHANGING_METHODS:
                    body = await request.body()
                    if len(body) > max_bytes:
                        return self._error_response(
                            status_code=413,
                            code="PAYLOAD_TOO_LARGE",
                            message=f"Ingestion payload exceeds maximum allowed size of {max_bytes} bytes.",
                            request_id=request_id,
                        )

            # 2. CSRF Origin validation for cookie-authenticated state-changing requests
            if request.method in _STATE_CHANGING_METHODS:
                has_session_cookie = SESSION_COOKIE_NAME in request.cookies
                auth_header = request.headers.get("Authorization", "")
                has_bearer = auth_header.lower().startswith("bearer ")
                origin = request.headers.get("Origin")

                if has_session_cookie and not has_bearer and origin:
                    normalized_origin = _normalize_origin(origin)
                    allowed_origins = {
                        _normalize_origin(o) for o in settings.cors_origins if _normalize_origin(o)
                    }
                    request_origin = f"{request.url.scheme.lower()}://{request.url.netloc.lower()}"
                    allowed_origins.add(request_origin)

                    if not normalized_origin or normalized_origin not in allowed_origins:
                        return self._error_response(
                            status_code=403,
                            code="FORBIDDEN",
                            message="Cross-origin state-changing request rejected by CSRF protection.",
                            request_id=request_id,
                        )

            response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000.0

            # Attach diagnostic headers to outgoing response
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"

            # Security headers
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

            return response
        finally:
            request_id_ctx_var.reset(token)

    @staticmethod
    def _error_response(status_code: int, code: str, message: str, request_id: str) -> JSONResponse:
        resp = JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "request_id": request_id,
                }
            },
        )
        resp.headers["X-Request-ID"] = request_id
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return resp
