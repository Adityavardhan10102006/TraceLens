"""Workspace and membership management endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.api.rbac import get_workspace_membership, require_role, slugify
from app.core.database import get_db
from app.core.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.models.audit import AuditLog
from app.models.user import User
from app.models.workspace import Project, Workspace, WorkspaceMember
from app.repositories.user import UserRepository
from app.repositories.workspace import ProjectRepository, WorkspaceRepository
from app.schemas.auth import UserResponse
from app.schemas.workspace import (
    ProjectCreateRequest,
    ProjectResponse,
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdateRequest,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces & Tenancy"])


@router.get(
    "",
    response_model=Dict[str, Any],
    summary="List workspaces for authenticated caller",
)
async def list_user_workspaces(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve all workspaces where the current user holds membership."""
    result = await db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, Workspace.id == WorkspaceMember.workspace_id)
        .where(WorkspaceMember.user_id == current_user.id)
    )
    workspaces = []
    for ws, role in result.all():
        data = WorkspaceResponse.model_validate(ws).model_dump()
        data["current_user_role"] = role
        workspaces.append(data)

    return {
        "data": workspaces,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new workspace",
)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new workspace and assign the creator as 'owner'."""
    slug = payload.slug or slugify(payload.name)
    if not slug:
        slug = f"workspace-{uuid.uuid4().hex[:8]}"

    ws_repo = WorkspaceRepository(db)
    existing = await ws_repo.get_by_slug(slug)
    if existing:
        slug = f"{slug}-{uuid.uuid4().hex[:6]}"

    workspace = await ws_repo.create(name=payload.name, slug=slug)
    # Creator is default Owner
    await ws_repo.add_member(workspace.id, current_user.id, role="owner")

    # Record AuditLog
    audit = AuditLog(
        workspace_id=workspace.id,
        actor_id=current_user.id,
        action="workspace.create",
        resource_type="workspace",
        resource_id=str(workspace.id),
        metadata_json={"name": workspace.name, "slug": workspace.slug},
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    resp_data = WorkspaceResponse.model_validate(workspace).model_dump()
    resp_data["current_user_role"] = "owner"
    return {
        "data": resp_data,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/{workspace_id}",
    response_model=Dict[str, Any],
    summary="Get workspace details",
)
async def get_workspace(
    workspace_id: uuid.UUID,
    request: Request,
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve workspace metadata if caller is a validated member."""
    ws_repo = WorkspaceRepository(db)
    workspace = await ws_repo.get_by_id(workspace_id)
    if not workspace:
        raise NotFoundError("Workspace not found.")

    data = WorkspaceResponse.model_validate(workspace).model_dump()
    data["current_user_role"] = membership.role
    return {
        "data": data,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.patch(
    "/{workspace_id}",
    response_model=Dict[str, Any],
    summary="Update workspace name",
)
async def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Update workspace name (Admin or Owner required)."""
    ws_repo = WorkspaceRepository(db)
    workspace = await ws_repo.get_by_id(workspace_id)
    if not workspace:
        raise NotFoundError("Workspace not found.")

    if payload.name:
        workspace.name = payload.name

    await db.commit()
    data = WorkspaceResponse.model_validate(workspace).model_dump()
    data["current_user_role"] = membership.role
    return {
        "data": data,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/{workspace_id}/members",
    response_model=Dict[str, Any],
    summary="List workspace members",
)
async def list_workspace_members(
    workspace_id: uuid.UUID,
    request: Request,
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all members and their roles within the workspace."""
    result = await db.execute(
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.user))
        .where(WorkspaceMember.workspace_id == workspace_id)
    )
    members = result.scalars().all()
    resp = []
    for m in members:
        m_dict = {
            "id": m.id,
            "workspace_id": m.workspace_id,
            "user_id": m.user_id,
            "role": m.role,
            "created_at": m.created_at,
            "user": UserResponse.model_validate(m.user).model_dump() if m.user else None,
        }
        resp.append(m_dict)

    return {
        "data": resp,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/{workspace_id}/members",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Add or invite member to workspace",
)
async def add_workspace_member(
    workspace_id: uuid.UUID,
    payload: WorkspaceMemberAddRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Add an existing user to workspace by email (Admin or Owner required)."""
    if payload.role not in ["owner", "admin", "engineer", "viewer"]:
        raise ValidationError(f"Invalid role '{payload.role}'. Must be owner, admin, engineer, or viewer.")

    # Only Owners can grant Owner role
    if payload.role == "owner" and membership.role != "owner":
        raise AuthorizationError("Only workspace owners can assign the owner role.")

    user_repo = UserRepository(db)
    target_user = await user_repo.get_by_email(payload.email)
    if not target_user:
        raise NotFoundError(f"No user found with email '{payload.email}'. User must register first.")

    ws_repo = WorkspaceRepository(db)
    existing_member = await ws_repo.get_member(workspace_id, target_user.id)
    if existing_member:
        raise ConflictError("User is already a member of this workspace.")

    member = await ws_repo.add_member(workspace_id, target_user.id, role=payload.role)

    # Audit log
    audit = AuditLog(
        workspace_id=workspace_id,
        actor_id=membership.user_id,
        action="member.add",
        resource_type="workspace_member",
        resource_id=str(member.id),
        metadata_json={"target_email": target_user.email, "role": payload.role},
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    return {
        "data": {
            "id": str(member.id),
            "workspace_id": str(member.workspace_id),
            "user_id": str(member.user_id),
            "role": member.role,
            "created_at": member.created_at.isoformat(),
            "user": UserResponse.model_validate(target_user).model_dump(),
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.patch(
    "/{workspace_id}/members/{member_id}",
    response_model=Dict[str, Any],
    summary="Modify member role",
)
async def update_member_role(
    workspace_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: WorkspaceMemberUpdateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Change a member's role (Admin or Owner required)."""
    if payload.role not in ["owner", "admin", "engineer", "viewer"]:
        raise ValidationError(f"Invalid role '{payload.role}'.")

    if payload.role == "owner" and membership.role != "owner":
        raise AuthorizationError("Only workspace owners can assign the owner role.")

    res = await db.execute(
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.user))
        .where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == workspace_id,
        )
    )
    target_member = res.scalars().first()
    if not target_member:
        raise NotFoundError("Workspace member not found.")

    # Prevent demoting the last owner
    if target_member.role == "owner" and payload.role != "owner":
        owners_count_res = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.role == "owner",
            )
        )
        if len(owners_count_res.scalars().all()) <= 1:
            raise ConflictError("Cannot demote the last owner of the workspace.")

    target_member.role = payload.role
    await db.commit()

    return {
        "data": {
            "id": str(target_member.id),
            "workspace_id": str(target_member.workspace_id),
            "user_id": str(target_member.user_id),
            "role": target_member.role,
            "user": UserResponse.model_validate(target_member.user).model_dump() if target_member.user else None,
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


# ==============================================================================
# Workspace Projects Endpoints (TRD §7)
# ==============================================================================

@router.get(
    "/{workspace_id}/projects",
    response_model=Dict[str, Any],
    summary="List projects in workspace",
)
async def list_workspace_projects(
    workspace_id: uuid.UUID,
    request: Request,
    membership: WorkspaceMember = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all projects within the tenant boundary."""
    proj_repo = ProjectRepository(db)
    projects = await proj_repo.list_by_workspace(workspace_id)
    return {
        "data": [ProjectResponse.model_validate(p).model_dump() for p in projects],
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/{workspace_id}/projects",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Create project in workspace",
)
async def create_workspace_project(
    workspace_id: uuid.UUID,
    payload: ProjectCreateRequest,
    request: Request,
    membership: WorkspaceMember = Depends(require_role("engineer")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new project in the workspace (Engineer, Admin, or Owner)."""
    slug = payload.slug or slugify(payload.name)
    if not slug:
        slug = f"proj-{uuid.uuid4().hex[:6]}"

    proj_repo = ProjectRepository(db)
    existing = await proj_repo.get_by_slug(workspace_id, slug)
    if existing:
        slug = f"{slug}-{uuid.uuid4().hex[:4]}"

    project = await proj_repo.create_in_workspace(
        workspace_id=workspace_id,
        name=payload.name,
        slug=slug,
        description=payload.description,
    )
    await db.commit()

    return {
        "data": ProjectResponse.model_validate(project).model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
