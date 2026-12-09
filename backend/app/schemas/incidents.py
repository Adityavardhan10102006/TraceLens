"""Pydantic schemas for Alert Rules, Incidents, Incident Events, and Runbooks."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

SUPPORTED_OPERATORS = (">", ">=", "<", "<=", "==", "!=")
SUPPORTED_AGGREGATIONS = ("avg", "sum", "min", "max", "count")
SUPPORTED_SEVERITIES = ("critical", "high", "warning", "low", "info")
SUPPORTED_INCIDENT_STATUSES = ("triggered", "acknowledged", "resolved", "open")


class AlertRuleCreateRequest(BaseModel):
    """Payload to create a deterministic alert rule."""

    name: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=1000)
    project_id: uuid.UUID = Field(..., description="Target project UUID within workspace")
    metric_target: str = Field(..., min_length=1, max_length=100, description="Metric name in ClickHouse")
    condition_operator: str = Field(default=">", description="One of >, >=, <, <=, ==, !=")
    threshold: float = Field(...)
    window_seconds: int = Field(default=300, ge=30, le=86400)
    evaluation_interval_seconds: int = Field(default=60, ge=15, le=3600)
    service_name: Optional[str] = Field(default=None, max_length=255)
    aggregation: str = Field(default="avg", description="One of avg, sum, min, max, count")
    severity: str = Field(default="high")
    is_enabled: bool = Field(default=True)
    runbook_id: Optional[uuid.UUID] = Field(default=None)

    @field_validator("condition_operator")
    @classmethod
    def validate_operator(cls, v: str) -> str:
        if v not in SUPPORTED_OPERATORS:
            raise ValueError(f"Unsupported operator '{v}'. Allowed: {SUPPORTED_OPERATORS}")
        return v

    @field_validator("aggregation")
    @classmethod
    def validate_aggregation(cls, v: str) -> str:
        if v not in SUPPORTED_AGGREGATIONS:
            raise ValueError(f"Unsupported aggregation '{v}'. Allowed: {SUPPORTED_AGGREGATIONS}")
        return v

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, v: str) -> str:
        v_low = v.lower().strip()
        if v_low not in SUPPORTED_SEVERITIES:
            raise ValueError(f"Unsupported severity '{v}'. Allowed: {SUPPORTED_SEVERITIES}")
        return v_low


class AlertRuleUpdateRequest(BaseModel):
    """Payload to update an alert rule."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=1000)
    condition_operator: Optional[str] = Field(default=None)
    threshold: Optional[float] = Field(default=None)
    window_seconds: Optional[int] = Field(default=None, ge=30, le=86400)
    evaluation_interval_seconds: Optional[int] = Field(default=None, ge=15, le=3600)
    service_name: Optional[str] = Field(default=None, max_length=255)
    aggregation: Optional[str] = Field(default=None)
    severity: Optional[str] = Field(default=None)
    is_enabled: Optional[bool] = Field(default=None)
    runbook_id: Optional[uuid.UUID] = Field(default=None)

    @field_validator("condition_operator")
    @classmethod
    def validate_operator(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in SUPPORTED_OPERATORS:
            raise ValueError(f"Unsupported operator '{v}'. Allowed: {SUPPORTED_OPERATORS}")
        return v

    @field_validator("aggregation")
    @classmethod
    def validate_aggregation(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in SUPPORTED_AGGREGATIONS:
            raise ValueError(f"Unsupported aggregation '{v}'. Allowed: {SUPPORTED_AGGREGATIONS}")
        return v

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v_low = v.lower().strip()
            if v_low not in SUPPORTED_SEVERITIES:
                raise ValueError(f"Unsupported severity '{v}'. Allowed: {SUPPORTED_SEVERITIES}")
            return v_low
        return v


class AlertRuleResponse(BaseModel):
    """Public representation of an alert rule."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: Optional[uuid.UUID] = None
    name: str
    description: Optional[str] = None
    metric_target: str
    condition_operator: str
    threshold: float
    window_seconds: int
    evaluation_interval_seconds: int
    service_name: Optional[str] = None
    aggregation: str
    severity: str
    is_enabled: bool
    runbook_id: Optional[uuid.UUID] = None
    last_evaluated_at: Optional[datetime] = None
    last_error: Optional[str] = None
    current_state: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# Incidents & Events
# ==============================================================================

class IncidentCreateRequest(BaseModel):
    """Payload to manually declare an incident."""

    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    project_id: Optional[uuid.UUID] = Field(default=None)
    service_id: Optional[uuid.UUID] = Field(default=None)
    runbook_id: Optional[uuid.UUID] = Field(default=None)
    severity: str = Field(default="high")

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, v: str) -> str:
        v_low = v.lower().strip()
        if v_low not in SUPPORTED_SEVERITIES:
            raise ValueError(f"Unsupported severity '{v}'. Allowed: {SUPPORTED_SEVERITIES}")
        return v_low


class IncidentUpdateRequest(BaseModel):
    """Payload to update incident status, severity, assignee, or runbook."""

    status: Optional[str] = Field(default=None, description="triggered, acknowledged, resolved")
    severity: Optional[str] = Field(default=None)
    assignee_id: Optional[uuid.UUID] = Field(default=None)
    runbook_id: Optional[uuid.UUID] = Field(default=None)
    resolution_notes: Optional[str] = Field(default=None, max_length=2000)


class IncidentResolveRequest(BaseModel):
    """Optional resolution notes when resolving an incident."""

    resolution_notes: Optional[str] = Field(default=None, max_length=2000)


class IncidentEventCreateRequest(BaseModel):
    """Payload to append a note or custom event to an incident timeline."""

    event_type: str = Field(default="comment", min_length=2, max_length=50)
    payload: Dict[str, Any] = Field(default_factory=dict)


class IncidentEventResponse(BaseModel):
    """Public representation of an incident timeline event."""

    id: uuid.UUID
    incident_id: uuid.UUID
    workspace_id: uuid.UUID
    event_type: str
    actor_id: Optional[uuid.UUID] = None
    actor_type: str
    payload: Dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IncidentResponse(BaseModel):
    """Public representation of an incident."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: Optional[uuid.UUID] = None
    service_id: Optional[uuid.UUID] = None
    alert_rule_id: Optional[uuid.UUID] = None
    runbook_id: Optional[uuid.UUID] = None
    alert_fingerprint: Optional[str] = None
    title: str
    description: Optional[str] = None
    severity: str
    status: str
    assignee_id: Optional[uuid.UUID] = None
    resolution_notes: Optional[str] = None
    created_at: datetime
    acknowledged_at: Optional[datetime] = None
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    events: List[IncidentEventResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# Runbooks
# ==============================================================================

class RunbookCreateRequest(BaseModel):
    """Payload to create an operational Markdown runbook."""

    name: str = Field(..., min_length=2, max_length=255)
    content_markdown: str = Field(..., min_length=1)
    service_id: Optional[uuid.UUID] = Field(default=None)
    alert_rule_id: Optional[uuid.UUID] = Field(default=None)


class RunbookUpdateRequest(BaseModel):
    """Payload to update an existing runbook."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    content_markdown: Optional[str] = Field(default=None, min_length=1)
    service_id: Optional[uuid.UUID] = Field(default=None)
    alert_rule_id: Optional[uuid.UUID] = Field(default=None)


class RunbookResponse(BaseModel):
    """Public representation of a runbook."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    content_markdown: str
    service_id: Optional[uuid.UUID] = None
    alert_rule_id: Optional[uuid.UUID] = Field(default=None)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
