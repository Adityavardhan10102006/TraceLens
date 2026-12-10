"""TraceLens Standardized Error Hierarchy & Exception Handlers.

Spec Reference: trd.md §6 & architecture.md §4.1
"""

from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_current_request_id, get_logger

logger = get_logger(__name__)


HTTP_422 = 422


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def build_error_response(
    status_code: int,
    code: str,
    message: str,
    details: Optional[Any] = None,
    request_id: Optional[str] = None,
) -> JSONResponse:
    """Construct an HTTP JSON response adhering to TRD §6 error envelope specification."""
    active_req_id = request_id or get_current_request_id() or str(uuid.uuid4())
    content: Dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
        },
        "meta": {
            "request_id": active_req_id,
            "timestamp": _utc_now_iso(),
        },
    }
    if details is not None:
        content["error"]["details"] = details

    return JSONResponse(status_code=status_code, content=content)


class AppException(Exception):
    """Base application exception for all domain and operational errors."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_SERVER_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class ValidationError(AppException):
    """Raised when client input fails business or structural validation."""

    def __init__(self, message: str, details: Optional[Any] = None) -> None:
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=HTTP_422,
            details=details,
        )


class PayloadTooLargeError(AppException):
    """Raised when a request payload exceeds configured size limits."""

    def __init__(self, message: str = "Payload exceeds maximum allowed size.", details: Optional[Any] = None) -> None:
        super().__init__(
            message=message,
            code="PAYLOAD_TOO_LARGE",
            status_code=413,
            details=details,
        )


class AuthenticationError(AppException):
    """Raised when authentication credentials are missing, invalid, or expired."""

    def __init__(self, message: str = "Authentication required.", details: Optional[Any] = None) -> None:
        super().__init__(
            message=message,
            code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class AuthorizationError(AppException):
    """Raised when an authenticated actor lacks required permissions."""

    def __init__(self, message: str = "Access denied for this resource.", details: Optional[Any] = None) -> None:
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
            details=details,
        )


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str, identifier: Any) -> None:
        super().__init__(
            message=f"{resource} with identifier '{identifier}' was not found.",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"resource": resource, "identifier": str(identifier)},
        )


class ConflictError(AppException):
    """Raised when a state collision or unique constraint violation occurs."""

    def __init__(self, message: str, details: Optional[Any] = None) -> None:
        super().__init__(
            message=message,
            code="CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class RateLimitExceededError(AppException):
    """Raised when a request exceeds configured rate limits."""

    def __init__(self, message: str = "Rate limit exceeded. Please retry later.") -> None:
        super().__init__(
            message=message,
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


class DatabaseUnavailableError(AppException):
    """Raised when persistence stores cannot be reached."""

    def __init__(self, message: str = "Persistence store is currently unavailable.") -> None:
        super().__init__(
            message=message,
            code="DATABASE_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class ExternalServiceError(AppException):
    """Raised when an external dependency (such as optional cloud LLM) fails or times out."""

    def __init__(self, service: str, message: str = "External service call failed.") -> None:
        super().__init__(
            message=message,
            code="EXTERNAL_SERVICE_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details={"service": service},
        )


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle domain AppException and serialize into standard envelope."""
    if exc.status_code >= 500:
        logger.error("Application error: %s (%s)", exc.message, exc.code, exc_info=True)
    else:
        logger.warning("Client request error: %s (%s)", exc.message, exc.code)

    return build_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle FastAPI/Pydantic request validation errors."""
    clean_errors = []
    for error in exc.errors():
        loc = " -> ".join(str(item) for item in error.get("loc", []))
        clean_errors.append({
            "location": loc,
            "message": error.get("msg", "Invalid value"),
            "type": error.get("type", "value_error"),
        })

    logger.warning("Request validation failed on path %s: %s", request.url.path, clean_errors)
    return build_error_response(
        status_code=HTTP_422,
        code="VALIDATION_ERROR",
        message="The request payload failed structural validation.",
        details=clean_errors,
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle standard FastAPI/Starlette HTTPExceptions."""
    code_mapping = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMIT_EXCEEDED",
        500: "INTERNAL_SERVER_ERROR",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
    }
    code = code_mapping.get(exc.status_code, "HTTP_ERROR")
    return build_error_response(
        status_code=exc.status_code,
        code=code,
        message=str(exc.detail),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unexpected internal exceptions. Prevents stack trace leak."""
    logger.exception("Unhandled server exception processing %s %s: %s", request.method, request.url.path, str(exc))
    return build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal error occurred. Please contact system administrator.",
    )


def register_error_handlers(app: FastAPI) -> None:
    """Register all standardized exception handlers on the FastAPI application instance."""
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
