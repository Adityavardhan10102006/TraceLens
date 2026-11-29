"""Pydantic schemas for Ingestion Keys and OTLP Telemetry Ingestion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class IngestionKeyCreateRequest(BaseModel):
    """Payload to generate a new ingestion key."""

    name: str = Field(..., min_length=2, max_length=100, description="Friendly label for the ingestion key")


class IngestionKeyResponse(BaseModel):
    """Public representation of an ingestion key."""

    id: uuid.UUID
    project_id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    key_prefix: str
    status: str
    created_at: datetime
    last_used_at: Optional[datetime] = None
    # raw_key is ONLY populated upon initial creation response
    raw_key: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# Telemetry Ingestion Payloads
# ==============================================================================

class TelemetryLogItem(BaseModel):
    """Single log event."""

    timestamp: Optional[datetime] = None
    severity_text: str = Field(default="INFO", max_length=20)
    severity_number: int = Field(default=9)
    body: str = Field(..., description="Log message or structured payload string")
    trace_id: Optional[str] = Field(default="", max_length=64)
    span_id: Optional[str] = Field(default="", max_length=32)
    service_name: Optional[str] = Field(default=None, max_length=100)
    attributes: Dict[str, str] = Field(default_factory=dict)


class TelemetrySpanItem(BaseModel):
    """Single distributed trace span."""

    timestamp: Optional[datetime] = None
    trace_id: str = Field(..., min_length=16, max_length=64)
    span_id: str = Field(..., min_length=8, max_length=32)
    parent_span_id: Optional[str] = Field(default="", max_length=32)
    span_name: str = Field(..., max_length=255)
    duration_ns: int = Field(default=0, ge=0)
    status_code: str = Field(default="UNSET", max_length=20)
    service_name: Optional[str] = Field(default=None, max_length=100)
    attributes: Dict[str, str] = Field(default_factory=dict)


class TelemetryMetricItem(BaseModel):
    """Single metric data point."""

    timestamp: Optional[datetime] = None
    metric_name: str = Field(..., max_length=255)
    metric_type: str = Field(default="gauge", max_length=50)
    unit: str = Field(default="1", max_length=50)
    value: float = Field(...)
    service_name: Optional[str] = Field(default=None, max_length=100)
    attributes: Dict[str, str] = Field(default_factory=dict)


class TelemetryIngestPayload(BaseModel):
    """Normalized payload containing logs, spans, or metrics."""

    logs: List[TelemetryLogItem] = Field(default_factory=list)
    spans: List[TelemetrySpanItem] = Field(default_factory=list)
    metrics: List[TelemetryMetricItem] = Field(default_factory=list)
