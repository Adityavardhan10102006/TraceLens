"""AI Investigation API endpoints.

Routes:
- POST /api/v1/incidents/{incident_id}/investigations
- GET /api/v1/incidents/{incident_id}/investigations
- GET /api/v1/investigations/{investigation_id}
- POST /api/v1/investigations/{investigation_id}/retry
- GET /api/v1/investigations/{investigation_id}/evidence
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.incidents import _get_incident_with_auth
from app.api.rbac import ROLE_HIERARCHY
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AuthorizationError, ConflictError, NotFoundError
from app.models.audit import AuditLog
from app.models.incident import AIInvestigation, Incident
from app.models.user import User
from app.models.workspace import WorkspaceMember
from app.schemas.investigation import AIInvestigationResponse
from app.services.investigation import InvestigationService

router = APIRouter(tags=["AI Investigations"])


async def _get_investigation_with_auth(
    investigation_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "viewer",
) -> AIInvestigation:
    res = await db.execute(select(AIInvestigation).where(AIInvestigation.id == investigation_id))
    inv = res.scalars().first()
    if not inv:
        raise NotFoundError("AIInvestigation", investigation_id)

    m_res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == inv.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    membership = m_res.scalars().first()
    if not membership:
        raise AuthorizationError("Access denied. You are not a member of this workspace.")

    if ROLE_HIERARCHY.get(membership.role, 0) < ROLE_HIERARCHY.get(min_role, 1):
        raise AuthorizationError(f"Insufficient privileges. Role '{min_role}' or higher required.")

    return inv


@router.post(
    "/incidents/{incident_id}/investigations",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Initiate an evidence-grounded AI investigation for an incident",
)
async def create_investigation(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Compile redacted evidence, invoke configured AI provider, validate citations, and store results."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="engineer")

    # Prevent duplicate concurrent active investigation
    active_res = await db.execute(
        select(AIInvestigation).where(
            AIInvestigation.incident_id == incident.id,
            AIInvestigation.workspace_id == incident.workspace_id,
            AIInvestigation.status.in_(("queued", "running")),
        )
    )
    if active_res.scalars().first():
        raise ConflictError("An investigation is already queued or running for this incident.")

    settings = get_settings()
    investigation = AIInvestigation(
        incident_id=incident.id,
        workspace_id=incident.workspace_id,
        provider=settings.ai_provider,
        model=settings.ai_model,
        status="queued",
        prompt_version="v1.0",
        evidence_manifest={},
    )
    db.add(investigation)
    await db.flush()

    await InvestigationService.execute_investigation(
        db,
        incident=incident,
        investigation=investigation,
        actor_id=current_user.id,
    )

    db.add(
        AuditLog(
            workspace_id=incident.workspace_id,
            actor_id=current_user.id,
            action="ai_investigation.create",
            resource_type="ai_investigation",
            resource_id=str(investigation.id),
            metadata_json={"incident_id": str(incident.id), "status": investigation.status},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    return {
        "data": AIInvestigationResponse.model_validate(investigation).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/incidents/{incident_id}/investigations",
    response_model=Dict[str, Any],
    summary="List AI investigations for an incident",
)
async def list_incident_investigations(
    incident_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all historical and current investigations for an incident."""
    incident = await _get_incident_with_auth(incident_id, current_user, db, min_role="viewer")
    res = await db.execute(
        select(AIInvestigation)
        .where(
            AIInvestigation.incident_id == incident.id,
            AIInvestigation.workspace_id == incident.workspace_id,
        )
        .order_by(desc(AIInvestigation.created_at))
    )
    items = res.scalars().all()
    return {
        "data": [AIInvestigationResponse.model_validate(item).model_dump() for item in items],
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/investigations/{investigation_id}",
    response_model=Dict[str, Any],
    summary="Get AI investigation details",
)
async def get_investigation_detail(
    investigation_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve structured investigation output and status."""
    inv = await _get_investigation_with_auth(investigation_id, current_user, db, min_role="viewer")
    return {
        "data": AIInvestigationResponse.model_validate(inv).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/investigations/{investigation_id}/evidence",
    response_model=Dict[str, Any],
    summary="Get redacted evidence bundle used for an investigation",
)
async def get_investigation_evidence(
    investigation_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve the redacted evidence manifest referenced by the investigation."""
    inv = await _get_investigation_with_auth(investigation_id, current_user, db, min_role="viewer")
    return {
        "data": inv.evidence_manifest,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/investigations/{investigation_id}/retry",
    response_model=Dict[str, Any],
    summary="Retry a failed or completed investigation",
)
async def retry_investigation(
    investigation_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Re-run an investigation with updated evidence (Engineer+ required)."""
    inv = await _get_investigation_with_auth(investigation_id, current_user, db, min_role="engineer")
    if inv.status in ("queued", "running"):
        raise ConflictError("Investigation is currently running.")

    inc_res = await db.execute(
        select(Incident).where(Incident.id == inv.incident_id, Incident.workspace_id == inv.workspace_id)
    )
    incident = inc_res.scalars().first()
    if not incident:
        raise NotFoundError("Incident", inv.incident_id)

    inv.retry_count = (inv.retry_count or 0) + 1
    inv.error_message = None
    inv.structured_result = None
    inv.completed_at = None

    await InvestigationService.execute_investigation(
        db,
        incident=incident,
        investigation=inv,
        actor_id=current_user.id,
    )
    await db.commit()

    return {
        "data": AIInvestigationResponse.model_validate(inv).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
