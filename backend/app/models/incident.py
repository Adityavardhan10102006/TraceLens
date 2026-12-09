"""TraceLens Alerting, Incident Management, AI Investigation, and Runbook Entities.

Spec Reference: PRD FR-08, FR-09, FR-10, FR-11 & trd.md §5.1 & architecture.md §3, §5
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID, JSONType


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AlertRule(Base):
    """Deterministic alert rule evaluating metric or query thresholds."""

    __tablename__ = "alert_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    metric_target: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    condition_operator: Mapped[str] = mapped_column(
        String(10), nullable=False, default=">"
    )
    threshold: Mapped[float] = mapped_column(
        Float(), nullable=False
    )
    window_seconds: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=300
    )
    evaluation_interval_seconds: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=60
    )
    service_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    aggregation: Mapped[str] = mapped_column(
        String(20), nullable=False, default="avg"
    )
    severity: Mapped[str] = mapped_column(
        String(50), nullable=False, default="warning"
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True
    )
    runbook_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("runbooks.id", ondelete="SET NULL", use_alter=True, name="fk_alert_rules_runbook_id"),
        nullable=True,
    )
    last_evaluated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    current_state: Mapped[str] = mapped_column(
        String(50), nullable=False, default="ok"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    workspace: Mapped[Any] = relationship("Workspace", back_populates="alert_rules")
    project: Mapped[Any] = relationship("Project", back_populates="alert_rules")
    incidents: Mapped[List[Incident]] = relationship("Incident", back_populates="alert_rule")

    def __repr__(self) -> str:
        return f"<AlertRule {self.name} [{self.metric_target} {self.condition_operator} {self.threshold}]>"


class Incident(Base):
    """Operational incident lifecycle tracking root cause, severity, and timeline."""

    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alert_rule_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("alert_rules.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    runbook_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("runbooks.id", ondelete="SET NULL", use_alter=True, name="fk_incidents_runbook_id"),
        nullable=True,
        index=True,
    )
    alert_fingerprint: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    severity: Mapped[str] = mapped_column(
        String(50), nullable=False, default="high"
    )
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="triggered"
    )
    assignee_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolution_notes: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    workspace: Mapped[Any] = relationship("Workspace", back_populates="incidents")
    alert_rule: Mapped[Optional[AlertRule]] = relationship("AlertRule", back_populates="incidents")
    assignee: Mapped[Optional[Any]] = relationship("User", back_populates="assigned_incidents")
    events: Mapped[List[IncidentEvent]] = relationship(
        "IncidentEvent", back_populates="incident", cascade="all, delete-orphan", order_by="IncidentEvent.created_at"
    )
    ai_investigations: Mapped[List[AIInvestigation]] = relationship(
        "AIInvestigation", back_populates="incident", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_incidents_workspace_status", "workspace_id", "status"),
        Index("ix_incidents_fingerprint_active", "alert_fingerprint", "status"),
    )

    def __repr__(self) -> str:
        return f"<Incident {self.id} [{self.severity}/{self.status}]: {self.title}>"


class IncidentEvent(Base):
    """Append-only incident timeline audit event."""

    __tablename__ = "incident_events"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="system"
    )
    payload: Mapped[Dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )

    # Relationships
    incident: Mapped[Incident] = relationship("Incident", back_populates="events")

    __table_args__ = (
        Index("ix_incident_events_incident_created", "incident_id", "created_at"),
    )


class AIInvestigation(Base):
    """User-requested AI investigation session citing structured evidence bundles."""

    __tablename__ = "ai_investigations"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    model: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="queued"
    )
    prompt_version: Mapped[str] = mapped_column(
        String(50), nullable=False, default="v1.0"
    )
    evidence_manifest: Mapped[Dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    structured_result: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONType(), nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    token_usage: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONType(), nullable=True
    )
    redaction_summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONType(), nullable=True
    )
    retry_count: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=0
    )
    duration_ms: Mapped[Optional[int]] = mapped_column(
        Integer(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    incident: Mapped[Incident] = relationship("Incident", back_populates="ai_investigations")

    __table_args__ = (
        Index("ix_ai_investigations_workspace_status", "workspace_id", "status"),
    )


class Runbook(Base):
    """Operational remediation guide associated with services and alerts."""

    __tablename__ = "runbooks"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    content_markdown: Mapped[str] = mapped_column(
        Text(), nullable=False
    )
    service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
    )
    alert_rule_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("alert_rules.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    workspace: Mapped[Any] = relationship("Workspace", back_populates="runbooks")

    __table_args__ = (
        Index("ix_runbooks_workspace_name", "workspace_id", "name"),
    )
