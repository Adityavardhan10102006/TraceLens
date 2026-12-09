"""Alert Rule management API endpoints.

TRD §7:
- GET /workspaces/{workspace_id}/alerts
- POST /workspaces/{workspace_id}/alerts
- GET /alerts/{alert_id}
- PATCH /alerts/{alert_id}
- DELETE /alerts/{alert_id}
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
from app.models.workspace import Project, WorkspaceMember
from app.repositories.incident import AlertRuleRepository
from app.schemas.incidents import (
    AlertRuleCreateRequest,
    AlertRuleResponse,
    AlertRuleUpdateRequest,
)
from app.services.alerting import AlertEvaluator

router = APIRouter(tags=["Alert Rules"])


async def _get_rule_with_auth(
    alert_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "viewer",
) -> AlertRule:
    res = await db.execute(select(AlertRule).where(AlertRule.id == alert_id))
    rule = res.scalars().first()
    if not rule:
        raise NotFoundError("AlertRule", alert_id)

    m_res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == rule.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    membership = m_res.scalars().first()
    if not membership:
        raise AuthorizationError("Access denied. You are not a member of this workspace.")

    if ROLE_HIERARCHY.get(membership.role, 0) < ROLE_HIERARCHY.get(min_role, 1):
        raise AuthorizationError(f"Insufficient privileges. Role '{min_role}' or higher required.")

    return rule


@router.get(
    "/workspaces/{workspace_id}/alerts",
    response_model=Dict[str, Any],
    summary="List alert rules in workspace",
)
async def list_workspace_alerts(
    workspace_id: uuid.UUID,
    request: Request,
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all alert rules within the authorized workspace."""
    repo = AlertRuleRepository(db)
    rules = await repo.list_by_workspace(workspace_id)
    return {
        "data": [AlertRuleResponse.model_validate(r).model_dump() for r in rules],
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/workspaces/{workspace_id}/alerts",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new alert rule",
)
async def create_workspace_alert(
    workspace_id: uuid.UUID,
    payload: AlertRuleCreateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("engineer")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Create a deterministic alert rule scoped to a workspace and project."""
    # Verify project belongs to this workspace
    proj_res = await db.execute(
        select(Project).where(Project.id == payload.project_id, Project.workspace_id == workspace_id)
    )
    if not proj_res.scalars().first():
        raise NotFoundError("Project", payload.project_id)

    # Verify runbook if supplied belongs to this workspace
    if payload.runbook_id:
        rb_res = await db.execute(
            select(Runbook).where(Runbook.id == payload.runbook_id, Runbook.workspace_id == workspace_id)
        )
        if not rb_res.scalars().first():
            raise NotFoundError("Runbook", payload.runbook_id)

    repo = AlertRuleRepository(db)
    rule = await repo.create_in_workspace(
        workspace_id=workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        metric_target=payload.metric_target,
        condition_operator=payload.condition_operator,
        threshold=payload.threshold,
        window_seconds=payload.window_seconds,
        evaluation_interval_seconds=payload.evaluation_interval_seconds,
        service_name=payload.service_name,
        aggregation=payload.aggregation,
        severity=payload.severity,
        is_enabled=payload.is_enabled,
        runbook_id=payload.runbook_id,
    )

    db.add(
        AuditLog(
            workspace_id=workspace_id,
            actor_id=membership.user_id,
            action="alert_rule.create",
            resource_type="alert_rule",
            resource_id=str(rule.id),
            metadata_json={"name": rule.name, "metric_target": rule.metric_target},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    return {
        "data": AlertRuleResponse.model_validate(rule).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/alerts/{alert_id}",
    response_model=Dict[str, Any],
    summary="Get alert rule details",
)
async def get_alert_rule(
    alert_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve a single alert rule."""
    rule = await _get_rule_with_auth(alert_id, current_user, db, min_role="viewer")
    return {
        "data": AlertRuleResponse.model_validate(rule).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.patch(
    "/alerts/{alert_id}",
    response_model=Dict[str, Any],
    summary="Update or toggle an alert rule",
)
async def update_alert_rule(
    alert_id: uuid.UUID,
    payload: AlertRuleUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Update alert rule thresholds, state, or runbook association."""
    rule = await _get_rule_with_auth(alert_id, current_user, db, min_role="engineer")

    if payload.runbook_id is not None:
        rb_res = await db.execute(
            select(Runbook).where(Runbook.id == payload.runbook_id, Runbook.workspace_id == rule.workspace_id)
        )
        if not rb_res.scalars().first():
            raise NotFoundError("Runbook", payload.runbook_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(rule, field, value)

    db.add(
        AuditLog(
            workspace_id=rule.workspace_id,
            actor_id=current_user.id,
            action="alert_rule.update",
            resource_type="alert_rule",
            resource_id=str(rule.id),
            metadata_json={"updated_fields": list(update_data.keys())},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    return {
        "data": AlertRuleResponse.model_validate(rule).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.delete(
    "/alerts/{alert_id}",
    response_model=Dict[str, Any],
    summary="Delete an alert rule",
)
async def delete_alert_rule(
    alert_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Permanently delete an alert rule."""
    rule = await _get_rule_with_auth(alert_id, current_user, db, min_role="engineer")
    ws_id = rule.workspace_id
    rule_name = rule.name

    await db.delete(rule)
    db.add(
        AuditLog(
            workspace_id=ws_id,
            actor_id=current_user.id,
            action="alert_rule.delete",
            resource_type="alert_rule",
            resource_id=str(alert_id),
            metadata_json={"name": rule_name},
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    return {
        "data": {"deleted": True, "alert_id": str(alert_id)},
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/alerts/{alert_id}/evaluate",
    response_model=Dict[str, Any],
    summary="Trigger immediate evaluation of an alert rule",
)
async def evaluate_alert_rule_now(
    alert_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Run deterministic evaluation immediately for diagnostics/testing."""
    rule = await _get_rule_with_auth(alert_id, current_user, db, min_role="engineer")
    result = await AlertEvaluator.evaluate_rule(db, rule)
    await db.commit()
    return {
        "data": {
            "rule_id": str(result.rule_id),
            "status": result.status,
            "observed_value": result.observed_value,
            "incident_id": str(result.incident_id) if result.incident_id else None,
            "created_new_incident": result.created_new_incident,
            "resolved_incident": result.resolved_incident,
            "error": result.error,
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
