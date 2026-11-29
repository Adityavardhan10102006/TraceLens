"""TraceLens Workspace, Project, Service, and Ingestion Key Entities.

Spec Reference: PRD FR-02, FR-03 & trd.md §5.1 & architecture.md §4.2, §4.3
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, List, Optional
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID

if TYPE_CHECKING:
    from app.models.audit import AuditLog
    from app.models.incident import AlertRule, Incident, Runbook
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Workspace(Base):
    """Primary tenant boundary container for all projects and resources."""

    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    slug: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    members: Mapped[List[WorkspaceMember]] = relationship(
        "WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan"
    )
    projects: Mapped[List[Project]] = relationship(
        "Project", back_populates="workspace", cascade="all, delete-orphan"
    )
    services: Mapped[List[Service]] = relationship(
        "Service", back_populates="workspace", cascade="all, delete-orphan"
    )
    ingestion_keys: Mapped[List[IngestionKey]] = relationship(
        "IngestionKey", back_populates="workspace", cascade="all, delete-orphan"
    )
    alert_rules: Mapped[List[AlertRule]] = relationship(
        "AlertRule", back_populates="workspace", cascade="all, delete-orphan"
    )
    incidents: Mapped[List[Incident]] = relationship(
        "Incident", back_populates="workspace", cascade="all, delete-orphan"
    )
    runbooks: Mapped[List[Runbook]] = relationship(
        "Runbook", back_populates="workspace", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[List[AuditLog]] = relationship(
        "AuditLog", back_populates="workspace", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Workspace {self.slug}>"


class WorkspaceMember(Base):
    """User membership and role assignment within a workspace."""

    __tablename__ = "workspace_members"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(
        String(50), nullable=False, default="engineer"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    workspace: Mapped[Workspace] = relationship("Workspace", back_populates="members")
    user: Mapped[User] = relationship("User", back_populates="workspace_memberships")

    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),
    )


class Project(Base):
    """Logical organization container within a workspace."""

    __tablename__ = "projects"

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
    slug: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    workspace: Mapped[Workspace] = relationship("Workspace", back_populates="projects")
    services: Mapped[List[Service]] = relationship(
        "Service", back_populates="project", cascade="all, delete-orphan"
    )
    ingestion_keys: Mapped[List[IngestionKey]] = relationship(
        "IngestionKey", back_populates="project", cascade="all, delete-orphan"
    )
    alert_rules: Mapped[List[AlertRule]] = relationship(
        "AlertRule", back_populates="project", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_workspace_project_slug"),
        Index("ix_projects_workspace_slug", "workspace_id", "slug"),
    )

    def __repr__(self) -> str:
        return f"<Project {self.slug}>"


class Service(Base):
    """Monitored application microservice or infrastructure component."""

    __tablename__ = "services"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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
    environment: Mapped[str] = mapped_column(
        String(100), nullable=False, default="production"
    )
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="no_data"
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    project: Mapped[Project] = relationship("Project", back_populates="services")
    workspace: Mapped[Workspace] = relationship("Workspace", back_populates="services")

    __table_args__ = (
        UniqueConstraint("project_id", "name", "environment", name="uq_service_env"),
        Index("ix_services_project_env", "project_id", "environment"),
        Index("ix_services_workspace_name", "workspace_id", "name"),
    )

    def __repr__(self) -> str:
        return f"<Service {self.name} [{self.environment}]>"


class IngestionKey(Base):
    """Cryptographic API key authenticating OpenTelemetry ingestion pipelines."""

    __tablename__ = "ingestion_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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
    key_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    key_prefix: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    rotated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    project: Mapped[Project] = relationship("Project", back_populates="ingestion_keys")
    workspace: Mapped[Workspace] = relationship("Workspace", back_populates="ingestion_keys")

    __table_args__ = (
        Index("ix_ingestion_keys_lookup", "key_hash", "status"),
    )

    @property
    def is_valid(self) -> bool:
        """Check whether the key is active and unexpired."""
        if self.status != "active" or self.revoked_at is not None:
            return False
        if self.expires_at is not None and self.expires_at <= datetime.now(timezone.utc):
            return False
        return True
