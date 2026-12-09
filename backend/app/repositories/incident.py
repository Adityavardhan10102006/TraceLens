"""Repositories for Incident, AlertRule, IncidentEvent, Runbook, and AIInvestigation entities."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.incident import (
    AIInvestigation,
    AlertRule,
    Incident,
    IncidentEvent,
    Runbook,
)
from app.repositories.base import TenantScopedRepository

ACTIVE_INCIDENT_STATUSES = ("open", "triggered", "acknowledged")


class IncidentRepository(TenantScopedRepository[Incident]):
    """Data access repository for incidents with tenant isolation."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Incident, session)

    async def get_with_details(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> Optional[Incident]:
        """Fetch incident with eagerly-loaded events, investigations, and assignee."""
        result = await self.session.execute(
            select(Incident)
            .options(
                selectinload(Incident.events),
                selectinload(Incident.ai_investigations),
                selectinload(Incident.assignee),
            )
            .where(
                Incident.id == incident_id,
                Incident.workspace_id == workspace_id,
            )
        )
        return result.scalars().first()

    async def get_active_by_fingerprint(
        self,
        workspace_id: uuid.UUID,
        fingerprint: str,
    ) -> Optional[Incident]:
        """Fetch active (open, triggered, or acknowledged) incident matching an alert fingerprint."""
        result = await self.session.execute(
            select(Incident).where(
                Incident.workspace_id == workspace_id,
                Incident.alert_fingerprint == fingerprint,
                Incident.status.in_(ACTIVE_INCIDENT_STATUSES),
            )
        )
        return result.scalars().first()

    async def list_filtered(
        self,
        workspace_id: uuid.UUID,
        *,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        project_id: Optional[uuid.UUID] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Incident]:
        """List incidents with optional status, severity, and project filters."""
        stmt = select(Incident).where(Incident.workspace_id == workspace_id)
        if status:
            stmt = stmt.where(Incident.status == status)
        if severity:
            stmt = stmt.where(Incident.severity == severity)
        if project_id:
            stmt = stmt.where(Incident.project_id == project_id)
        stmt = stmt.order_by(desc(Incident.created_at)).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_by_status(
        self,
        workspace_id: uuid.UUID,
        status: str,
        *,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Incident]:
        """List incidents filtered by status."""
        return await self.list_filtered(workspace_id, status=status, skip=skip, limit=limit)

    async def acknowledge_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Optional[Incident]:
        """Transition incident from triggered/open to acknowledged."""
        now = datetime.now(timezone.utc)
        incident = await self.get_by_id_in_workspace(incident_id, workspace_id)
        if not incident or incident.status not in ("triggered", "open"):
            return None
        incident.status = "acknowledged"
        incident.acknowledged_at = now
        incident.assignee_id = user_id
        await self.session.flush()
        return incident

    async def resolve_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
        resolution_notes: Optional[str] = None,
    ) -> Optional[Incident]:
        """Mark incident as resolved."""
        now = datetime.now(timezone.utc)
        incident = await self.get_by_id_in_workspace(incident_id, workspace_id)
        if not incident or incident.status == "resolved":
            return None
        incident.status = "resolved"
        incident.resolved_at = now
        if resolution_notes is not None:
            incident.resolution_notes = resolution_notes
        await self.session.flush()
        return incident

    async def reopen_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> Optional[Incident]:
        """Reopen a resolved incident back to triggered state."""
        incident = await self.get_by_id_in_workspace(incident_id, workspace_id)
        if not incident or incident.status != "resolved":
            return None
        incident.status = "triggered"
        incident.resolved_at = None
        await self.session.flush()
        return incident


class IncidentEventRepository(TenantScopedRepository[IncidentEvent]):
    """Data access repository for append-only incident timeline events."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(IncidentEvent, session)

    async def record_event(
        self,
        *,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
        event_type: str,
        actor_id: Optional[uuid.UUID] = None,
        actor_type: str = "system",
        payload: Optional[Dict[str, Any]] = None,
    ) -> IncidentEvent:
        """Append a chronological event to an incident timeline."""
        return await self.create_in_workspace(
            workspace_id=workspace_id,
            incident_id=incident_id,
            event_type=event_type,
            actor_id=actor_id,
            actor_type=actor_type,
            payload=payload or {},
        )

    async def list_for_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[IncidentEvent]:
        """List timeline events for an incident in chronological order."""
        result = await self.session.execute(
            select(IncidentEvent)
            .where(
                IncidentEvent.incident_id == incident_id,
                IncidentEvent.workspace_id == workspace_id,
            )
            .order_by(IncidentEvent.created_at.asc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()


class AlertRuleRepository(TenantScopedRepository[AlertRule]):
    """Data access repository for alert rules."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(AlertRule, session)

    async def list_enabled(self, workspace_id: uuid.UUID) -> Sequence[AlertRule]:
        """List all active evaluation rules for a workspace."""
        result = await self.session.execute(
            select(AlertRule).where(
                AlertRule.workspace_id == workspace_id,
                AlertRule.is_enabled.is_(True),
            )
        )
        return result.scalars().all()

    async def list_all_enabled(self) -> Sequence[AlertRule]:
        """List all enabled alert rules across all workspaces for background evaluation."""
        result = await self.session.execute(
            select(AlertRule).where(AlertRule.is_enabled.is_(True))
        )
        return result.scalars().all()


class RunbookRepository(TenantScopedRepository[Runbook]):
    """Data access repository for operational Markdown runbooks."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Runbook, session)


class AIInvestigationRepository(TenantScopedRepository[AIInvestigation]):
    """Data access repository for AI root-cause investigations."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(AIInvestigation, session)

    async def get_latest_for_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> Optional[AIInvestigation]:
        """Fetch latest investigation for an incident."""
        result = await self.session.execute(
            select(AIInvestigation)
            .where(
                AIInvestigation.incident_id == incident_id,
                AIInvestigation.workspace_id == workspace_id,
            )
            .order_by(desc(AIInvestigation.created_at))
        )
        return result.scalars().first()
