"""Repositories for Incident, AlertRule, IncidentEvent, and AIInvestigation entities."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, Sequence
from sqlalchemy import desc, select, update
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
        """Fetch active (triggered or acknowledged) incident matching an alert fingerprint for deduplication."""
        result = await self.session.execute(
            select(Incident).where(
                Incident.workspace_id == workspace_id,
                Incident.alert_fingerprint == fingerprint,
                Incident.status.in_(["triggered", "acknowledged"]),
            )
        )
        return result.scalars().first()

    async def list_by_status(
        self,
        workspace_id: uuid.UUID,
        status: str,
        *,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Incident]:
        """List incidents filtered by status."""
        result = await self.session.execute(
            select(Incident)
            .where(
                Incident.workspace_id == workspace_id,
                Incident.status == status,
            )
            .order_by(desc(Incident.created_at))
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def acknowledge_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Optional[Incident]:
        """Transition incident from triggered to acknowledged."""
        now = datetime.now(timezone.utc)
        incident = await self.get_by_id_in_workspace(incident_id, workspace_id)
        if not incident or incident.status != "triggered":
            return None
        incident.status = "acknowledged"
        incident.acknowledged_at = now
        incident.assigned_to = user_id
        await self.session.flush()
        return incident

    async def resolve_incident(
        self,
        incident_id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> Optional[Incident]:
        """Mark incident as resolved."""
        now = datetime.now(timezone.utc)
        incident = await self.get_by_id_in_workspace(incident_id, workspace_id)
        if not incident or incident.status == "resolved":
            return None
        incident.status = "resolved"
        incident.resolved_at = now
        await self.session.flush()
        return incident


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
