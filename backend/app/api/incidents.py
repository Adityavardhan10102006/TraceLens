"""Incident Lifecycle & Timeline API endpoints.

TRD §7:
- GET /workspaces/{workspace_id}/incidents
- POST /workspaces/{workspace_id}/incidents
- GET /incidents/{incident_id}
- PATCH /incidents/{incident_id}
- GET /incidents/{incident_id}/events
- POST /incidents/{incident_id}/events
- POST /incidents/{incident_id}/acknowledge
- POST /incidents/{incident_id}/resolve
- POST /incidents/{incident_id}/reopen
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.rbac import ROLE_HIERARCHY, get_workspace_membership, require_role
from app.core.database import get_db
from app.core.errors import AuthorizationError, NotFoundError
from app.models.audit import AuditLog
from app.models.incident import Incident, Runbook
from app.models.user import User
from app.models.workspace import Project, Service, WorkspaceMember
from app.repositories.incident import IncidentEventRepository, IncidentRepository
from app.schemas.incidents import (
    IncidentCreateRequest,
    IncidentEventCreateRequest,
    IncidentEventResponse,
    IncidentResolveRequest,
    IncidentResponse,
    IncidentUpdateRequest,
)
from app.services.alerting import IncidentLifecycleService

router = APIRouter(tags=["Incidents"])


async def _get_incident_with_auth(
    incident_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "viewer",
    with_details: bool = False,
) -> Incident:
    res = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = res.scalars().first()
    if not incident:
        raise NotFoundError("Incident", incident_id)

    m_res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == incident.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    membership = m_res.scalars().first()
    if not membership:
        raise AuthorizationError("Access denied. You are not a member of this workspace.")

    if ROLE_HIERARCHY.get(membership.role, 0) < ROLE_HIERARCHY.get(min_role, 1):
        raise AuthorizationError(f"Insufficient privileges. Role '{min_role}' or higher required.")

    if with_details:
        repo = IncidentRepository(db)
        detailed = await repo.get_with_details(incident_id, incident.workspace_id)
        if detailed:
            return detailed

    return incident


@router.get(
    "/workspaces/{workspace_id}/incidents",
    response_model=Dict[str, Any],
    summary="List incidents in workspace",
)
async def list_workspace_incidents(
    workspace_id: uuid.UUID,
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    severity: Optional[str] = Query(None, description="Filter by severity"),
    project_id: Optional[uuid.UUID] = Query(None, description="Filter by project"),
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List incidents within the authorized workspace."""
    repo = IncidentRepository(db)
    incidents = await repo.list_filtered(
        workspace_id,
        status=status_filter,
        severity=severity,
        project_id=project_id,
        skip=skip,
        limit=limit,
    )
    items = []
    for inc in incidents:
        d = {
            "id": inc.id,
            "workspace_id": inc.workspace_id,
            "project_id": inc.project_id,
            "service_id": inc.service_id,
            "alert_rule_id": inc.alert_rule_id,
            "runbook_id": inc.runbook_id,
            "alert_fingerprint": inc.alert_fingerprint,
            "title": inc.title,
            "description": inc.description,
            "severity": inc.severity,
            "status": inc.status,
            "assignee_id": inc.assignee_id,
            "resolution_notes": inc.resolution_notes,
            "created_at": inc.created_at,
            "acknowledged_at": inc.acknowledged_at,
            "updated_at": inc.updated_at,
            "resolved_at": inc.resolved_at,
            "events": [],
        }
        items.append(IncidentResponse(**d).model_dump())

    return {
        "data": items,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/workspaces/{workspace_id}/incidents",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Declare an incident manually",
)
async def create_workspace_incident(
    workspace_id: uuid.UUID,
    payload: IncidentCreateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("engineer")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Manually declare a new incident and record its initial timeline event."""
    if payload.project_id:
        p_res = await db.execute(
            select(Project).where(Project.id == payload.project_id, Project.workspace_id == workspace_id)
        )
        if not p_res.scalars().first():
            raise NotFoundError("Project", payload.project_id)

    if payload.service_id:
        s_res = await db.execute(
            select(Service).where(Service.id == payload.service_id, Service.workspace_id == workspace_id)
        )
        if not s_res.scalars().first():
            raise NotFoundError("Service", payload.service_id)

    if payload.runbook_id:
        rb_res = await db.execute(
            select(Runbook).where(Runbook.id == payload.runbook_id, Runbook.workspace_id == workspace_id)
        )
        if not rb_res.scalars().first():
            raise NotFoundError("Runbook", payload.runbook_id)

    inc_repo = IncidentRepository(db)
    event_repo = IncidentEventRepository(db)

    incident = await inc_repo.create_in_workspace(
        workspace_id=workspace_id,
        project_id=payload.project_id,
        service_id=payload.service_id,
        runbook_id=payload.runbook_id,
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        status="triggered",
    )
    await event_repo.record_event(
        incident_id=incident.id,
        workspace_id=workspace_id,
        event_type="incident_triggered",
        actor_id=membership.user_id,
        actor_type="user",
        payload={"manual": True, "severity": payload.severity},
    )
    db.add(
        AuditLog(
            workspace_id=workspace_id,
            actor_id=membership.user_id,
            action="incident.create",
            resource_type="incident",
            resource_id=str(incident.id),
            metadata_json={"title": incident.title, "severity": incident.severity},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    detailed = await inc_repo.get_with_details(incident.id, workspace_id)
    return {
        "data": IncidentResponse.model_validate(detailed).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/incidents/{incident_id}",
    response_model=Dict[str, Any],
    summary="Get incident details and timeline",
)
async def get_incident_detail(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve incident metadata and chronological event timeline."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="viewer", with_details=True)
    return {
        "data": IncidentResponse.model_validate(incident).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.patch(
    "/incidents/{incident_id}",
    response_model=Dict[str, Any],
    summary="Update incident metadata or status",
)
async def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Update incident severity, assignee, runbook, or transition status."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer", with_details=True)
    event_repo = IncidentEventRepository(db)

    if payload.runbook_id is not None:
        rb_res = await db.execute(
            select(Runbook).where(Runbook.id == payload.runbook_id, Runbook.workspace_id == incident.workspace_id)
        )
        if not rb_res.scalars().first():
            raise NotFoundError("Runbook", payload.runbook_id)
        incident.runbook_id = payload.runbook_id
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type="runbook_associated",
            actor_id=current_user.id,
            actor_type="user",
            payload={"runbook_id": str(payload.runbook_id)},
        )

    if payload.severity is not None and payload.severity != incident.severity:
        old_sev = incident.severity
        incident.severity = payload.severity
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type="severity_changed",
            actor_id=current_user.id,
            actor_type="user",
            payload={"from_severity": old_sev, "to_severity": payload.severity},
        )

    if payload.assignee_id is not None and payload.assignee_id != incident.assignee_id:
        m_res = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == incident.workspace_id,
                WorkspaceMember.user_id == payload.assignee_id,
            )
        )
        if not m_res.scalars().first():
            raise NotFoundError("WorkspaceMember", payload.assignee_id)
        incident.assignee_id = payload.assignee_id
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type="assignee_changed",
            actor_id=current_user.id,
            actor_type="user",
            payload={"assignee_id": str(payload.assignee_id)},
        )

    if payload.status is not None and payload.status != incident.status:
        await IncidentLifecycleService.transition_status(
            db,
            incident=incident,
            new_status=payload.status,
            actor_id=current_user.id,
            actor_type="user",
            resolution_notes=payload.resolution_notes,
        )

    await db.commit()
    repo = IncidentRepository(db)
    refreshed = await repo.get_with_details(incident.id, incident.workspace_id)
    return {
        "data": IncidentResponse.model_validate(refreshed).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/incidents/{incident_id}/acknowledge",
    response_model=Dict[str, Any],
    summary="Acknowledge an incident",
)
async def acknowledge_incident(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Transition incident to acknowledged and assign to caller."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer")
    await IncidentLifecycleService.transition_status(
        db,
        incident=incident,
        new_status="acknowledged",
        actor_id=current_user.id,
        actor_type="user",
    )
    await db.commit()
    repo = IncidentRepository(db)
    refreshed = await repo.get_with_details(incident.id, incident.workspace_id)
    return {
        "data": IncidentResponse.model_validate(refreshed).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/incidents/{incident_id}/resolve",
    response_model=Dict[str, Any],
    summary="Resolve an incident",
)
async def resolve_incident(
    incident_id: uuid.UUID,
    request: Request,
    payload: Optional[IncidentResolveRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Transition incident to resolved."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer")
    notes = payload.resolution_notes if payload else None
    await IncidentLifecycleService.transition_status(
        db,
        incident=incident,
        new_status="resolved",
        actor_id=current_user.id,
        actor_type="user",
        resolution_notes=notes,
    )
    await db.commit()
    repo = IncidentRepository(db)
    refreshed = await repo.get_with_details(incident.id, incident.workspace_id)
    return {
        "data": IncidentResponse.model_validate(refreshed).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/incidents/{incident_id}/reopen",
    response_model=Dict[str, Any],
    summary="Reopen a resolved incident",
)
async def reopen_incident(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Reopen a resolved incident back to triggered state."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer")
    await IncidentLifecycleService.transition_status(
        db,
        incident=incident,
        new_status="triggered",
        actor_id=current_user.id,
        actor_type="user",
    )
    await db.commit()
    repo = IncidentRepository(db)
    refreshed = await repo.get_with_details(incident.id, incident.workspace_id)
    return {
        "data": IncidentResponse.model_validate(refreshed).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/incidents/{incident_id}/events",
    response_model=Dict[str, Any],
    summary="List chronological timeline events for an incident",
)
async def list_incident_events(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve immutable incident timeline events in chronological order."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="viewer")
    event_repo = IncidentEventRepository(db)
    events = await event_repo.list_for_incident(incident.id, incident.workspace_id)
    return {
        "data": [IncidentEventResponse.model_validate(e).model_dump() for e in events],
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/incidents/{incident_id}/events",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Append a user note or event to incident timeline",
)
async def append_incident_event(
    incident_id: uuid.UUID,
    payload: IncidentEventCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Append an event or operator note to the incident timeline."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer")
    event_repo = IncidentEventRepository(db)
    event = await event_repo.record_event(
        incident_id=incident.id,
        workspace_id=incident.workspace_id,
        event_type=payload.event_type,
        actor_id=current_user.id,
        actor_type="user",
        payload=payload.payload,
    )
    await db.commit()
    return {
        "data": IncidentEventResponse.model_validate(event).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
