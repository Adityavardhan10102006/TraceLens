"""Pydantic query and response schemas for Logs, Traces, and Metrics.

Follows TRD §6, §7 conventions with standardized envelopes, ISO-8601 timestamps,
and cursor-based pagination.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PaginationMeta(BaseModel):
    """Cursor-based pagination metadata."""

    total_count: int
    limit: int
    has_more: bool
    next_cursor: Optional[str] = None


class LogRecordResponse(BaseModel):
    """Public representation of an ingested log line."""

    timestamp: str
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    service_id: uuid.UUID
    service_name: str
    severity_text: str
    severity_number: int
    body: str
    trace_id: Optional[str] = ""
    span_id: Optional[str] = ""
    attributes: Dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)


class LogsQueryResponse(BaseModel):
    """Response payload for log search."""

    items: List[LogRecordResponse]
    pagination: PaginationMeta


class TraceSummaryResponse(BaseModel):
    """Public representation of a summarized trace."""

    trace_id: str
    root_service_name: str
    root_span_name: str
    start_time: str
    end_time: str
    duration_ms: float
    span_count: int
    has_errors: bool
    status_code: str


class TracesQueryResponse(BaseModel):
    """Response payload for trace search."""

    items: List[TraceSummaryResponse]
    pagination: PaginationMeta


class SpanDetailResponse(BaseModel):
    """Public representation of an individual span in a trace tree."""

    span_id: str
    parent_span_id: Optional[str] = ""
    trace_id: str
    span_name: str
    service_name: str
    start_time: str
    duration_ms: float
    status_code: str
    attributes: Dict[str, str] = Field(default_factory=dict)


class TraceDetailResponse(BaseModel):
    """Full detail of a distributed trace including span tree and correlated logs."""

    trace_id: str
    root_service_name: str
    root_span_name: str
    start_time: str
    end_time: str
    duration_ms: float
    span_count: int
    status_code: str = "OK"
    spans: List[SpanDetailResponse]
    correlated_logs: List[LogRecordResponse] = Field(default_factory=list)


class MetricDataPoint(BaseModel):
    """Single timestamped metric point."""

    timestamp: str
    value: float


class MetricSeriesResponse(BaseModel):
    """A single metric series with attributes/dimensions."""

    metric_name: str
    metric_type: str
    unit: str
    service_name: Optional[str] = None
    attributes: Dict[str, str] = Field(default_factory=dict)
    values: List[MetricDataPoint]


class MetricsQueryResponse(BaseModel):
    """Response payload for metrics query."""

    series: List[MetricSeriesResponse]
