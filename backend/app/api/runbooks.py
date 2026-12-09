"""Runbook management API endpoints.

Provides CRUD for Markdown operational runbooks scoped to workspaces,
with optional service and alert rule associations.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.rbac import ROLE_HIERARCHY, get_workspace_membership, require_role
from app.core.database import get_db
from app.core.errors import AuthorizationError, NotFoundError
from app.models.audit import AuditLog
from app.models.incident import AlertRule, Runbook
from app.models.user import User
from app.models.workspace import Service, WorkspaceMember
from app.repositories.incident import RunbookRepository
from app.schemas.incidents import RunbookCreateRequest, RunbookResponse, RunbookUpdateRequest

router = APIRouter(tags=["Runbooks"])


async def _get_runbook_with_auth(
    runbook_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "viewer",
) -> Runbook:
    res = await db.execute(select(Runbook).where(Runbook.id == runbook_id))
    runbook = res.scalars().first()
    if not runbook:
        raise NotFoundError("Runbook", runbook_id)

    m_res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == runbook.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    membership = m_res.scalars().first()
    if not membership:
        raise AuthorizationError("Access denied. You are not a member of this workspace.")

    if ROLE_HIERARCHY.get(membership.role, 0) < ROLE_HIERARCHY.get(min_role, 1):
        raise AuthorizationError(f"Insufficient privileges. Role '{min_role}' or higher required.")

    return runbook


@router.get(
    "/workspaces/{workspace_id}/runbooks",
    response_model=Dict[str, Any],
    summary="List runbooks in workspace",
)
async def list_workspace_runbooks(
    workspace_id: uuid.UUID,
    request: Request,
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all runbooks within the authorized workspace."""
    repo = RunbookRepository(db)
    runbooks = await repo.list_by_workspace(workspace_id)
    return {
        "data": [RunbookResponse.model_validate(rb).model_dump() for rb in runbooks],
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/workspaces/{workspace_id}/runbooks",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Markdown runbook",
)
async def create_workspace_runbook(
    workspace_id: uuid.UUID,
    payload: RunbookCreateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("engineer")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Create a runbook associated with the workspace and optionally a service/alert rule."""
    if payload.service_id:
        s_res = await db.execute(
            select(Service).where(Service.id == payload.service_id, Service.workspace_id == workspace_id)
        )
        if not s_res.scalars().first():
            raise NotFoundError("Service", payload.service_id)

    if payload.alert_rule_id:
        a_res = await db.execute(
            select(AlertRule).where(AlertRule.id == payload.alert_rule_id, AlertRule.workspace_id == workspace_id)
        )
        if not a_res.scalars().first():
            raise NotFoundError("AlertRule", payload.alert_rule_id)

    repo = RunbookRepository(db)
    runbook = await repo.create_in_workspace(
        workspace_id=workspace_id,
        name=payload.name,
        content_markdown=payload.content_markdown,
        service_id=payload.service_id,
        alert_rule_id=payload.alert_rule_id,
    )

    db.add(
        AuditLog(
            workspace_id=workspace_id,
            actor_id=membership.user_id,
            action="runbook.create",
            resource_type="runbook",
            resource_id=str(runbook.id),
            metadata_json={"name": runbook.name},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    return {
        "data": RunbookResponse.model_validate(runbook).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/runbooks/{runbook_id}",
    response_model=Dict[str, Any],
    summary="Get runbook details",
)
async def get_runbook(
    runbook_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve runbook details and Markdown content."""
    runbook = await _get_runbook_with_auth(runbook_id, current_user, db, min_role="viewer")
    return {
        "data": RunbookResponse.model_validate(runbook).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.patch(
    "/runbooks/{runbook_id}",
    response_model=Dict[str, Any],
    summary="Update a runbook",
)
async def update_runbook(
    runbook_id: uuid.UUID,
    payload: RunbookUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Update runbook name, Markdown content, or associations."""
    runbook = await _get_runbook_with_auth(runbook_id, current_user, db, min_role="engineer")

    if payload.service_id:
        s_res = await db.execute(
            select(Service).where(Service.id == payload.service_id, Service.workspace_id == runbook.workspace_id)
        )
        if not s_res.scalars().first():
            raise NotFoundError("Service", payload.service_id)

    if payload.alert_rule_id:
        a_res = await db.execute(
            select(AlertRule).where(AlertRule.id == payload.alert_rule_id, AlertRule.workspace_id == runbook.workspace_id)
        )
        if not a_res.scalars().first():
            raise NotFoundError("AlertRule", payload.alert_rule_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(runbook, field, value)

    await db.commit()
    return {
        "data": RunbookResponse.model_validate(runbook).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.delete(
    "/runbooks/{runbook_id}",
    response_model=Dict[str, Any],
    summary="Delete a runbook",
)
async def delete_runbook(
    runbook_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Delete a runbook permanently."""
    runbook = await _get_runbook_with_auth(runbook_id, current_user, db, min_role="engineer")
    await db.delete(runbook)
    await db.commit()
    return {
        "data": {"deleted": True, "runbook_id": str(runbook_id)},
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
