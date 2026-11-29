"""TraceLens Shared API Contracts & Envelope Schemas.

Spec Reference: trd.md §6
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Generic, List, Literal, Optional, TypeVar
import uuid

from pydantic import BaseModel, Field

T = TypeVar("T")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MetaResponse(BaseModel):
    """Standard metadata container for API responses."""
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = Field(default_factory=utc_now_iso)


class SuccessResponse(BaseModel, Generic[T]):
    """Standard success envelope wrapping data payloads."""
    data: T
    meta: MetaResponse = Field(default_factory=MetaResponse)


class ErrorDetail(BaseModel):
    """Detailed error object conforming to TRD §6."""
    code: str
    message: str
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    """Standard error envelope matching TRD §6."""
    error: ErrorDetail
    meta: MetaResponse = Field(default_factory=MetaResponse)


class ComponentHealth(BaseModel):
    """Health status representation for individual infrastructure components."""
    status: Literal["healthy", "degraded", "unhealthy"] = "healthy"
    message: Optional[str] = None
    latency_ms: Optional[float] = None


class HealthResponse(BaseModel):
    """Response structure for readiness and detailed health diagnostics."""
    status: Literal["ok", "ready", "degraded", "unready"]
    version: str
    environment: str
    timestamp: str = Field(default_factory=utc_now_iso)
    components: Optional[Dict[str, ComponentHealth]] = None
