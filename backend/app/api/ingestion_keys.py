"""Ingestion key management API endpoints.

TRD §7:
- POST /projects/{project_id}/ingestion-keys
- GET /projects/{project_id}/ingestion-keys
- POST /ingestion-keys/{key_id}/rotate
- DELETE /ingestion-keys/{key_id}
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.rbac import require_role
from app.core.database import get_db
from app.core.errors import AuthorizationError, NotFoundError
from app.core.security import generate_ingestion_key
from app.models.audit import AuditLog
from app.models.user import User
from app.models.workspace import IngestionKey, Project, WorkspaceMember
from app.repositories.workspace import IngestionKeyRepository
from app.schemas.telemetry import IngestionKeyCreateRequest, IngestionKeyResponse

router = APIRouter(tags=["Ingestion Keys"])


async def verify_project_access(
    project_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Project:
    """Ensure project exists and user is a member of its parent workspace."""
    p_res = await db.execute(select(Project).where(Project.id == project_id))
    project = p_res.scalars().first()
    if not project:
        raise NotFoundError("Project not found.")

    m_res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == project.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    membership = m_res.scalars().first()
    if not membership:
        raise AuthorizationError("Access denied. You do not belong to the parent workspace.")

    return project


@router.get(
    "/projects/{project_id}/ingestion-keys",
    response_model=Dict[str, Any],
    summary="List ingestion keys for a project",
)
async def list_project_ingestion_keys(
    project_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List all active and inactive ingestion keys (never reveals plaintext keys)."""
    project = await verify_project_access(project_id, current_user, db)

    res = await db.execute(
        select(IngestionKey).where(
            IngestionKey.project_id == project.id,
            IngestionKey.workspace_id == project.workspace_id,
        )
    )
    keys = res.scalars().all()
    resp_keys = [IngestionKeyResponse.model_validate(k).model_dump() for k in keys]
    return {
        "data": resp_keys,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/projects/{project_id}/ingestion-keys",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new ingestion key",
)
async def create_project_ingestion_key(
    project_id: uuid.UUID,
    payload: IngestionKeyCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Generate and persist a new ingestion key. Plaintext key is displayed ONCE."""
    project = await verify_project_access(project_id, current_user, db)

    raw_key, key_prefix, key_hash = generate_ingestion_key()

    key_repo = IngestionKeyRepository(db)
    key = await key_repo.create(
        project_id=project.id,
        workspace_id=project.workspace_id,
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        status="active",
    )

    # Audit log
    audit = AuditLog(
        workspace_id=project.workspace_id,
        actor_id=current_user.id,
        action="ingestion_key.create",
        resource_type="ingestion_key",
        resource_id=str(key.id),
        metadata_json={"key_name": key.name, "key_prefix": key_prefix},
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    resp_data = IngestionKeyResponse.model_validate(key).model_dump()
    resp_data["raw_key"] = raw_key  # Plaintext key revealed once
    return {
        "data": resp_data,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/ingestion-keys/{key_id}/rotate",
    response_model=Dict[str, Any],
    summary="Rotate an existing ingestion key",
)
async def rotate_ingestion_key(
    key_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Rotate key by replacing its hash and returning a new raw secret."""
    res = await db.execute(select(IngestionKey).where(IngestionKey.id == key_id))
    key = res.scalars().first()
    if not key:
        raise NotFoundError("Ingestion key not found.")

    await verify_project_access(key.project_id, current_user, db)

    raw_key, key_prefix, key_hash = generate_ingestion_key()
    key.key_prefix = key_prefix
    key.key_hash = key_hash
    key.status = "active"

    audit = AuditLog(
        workspace_id=key.workspace_id,
        actor_id=current_user.id,
        action="ingestion_key.rotate",
        resource_type="ingestion_key",
        resource_id=str(key.id),
        metadata_json={"key_name": key.name, "new_prefix": key_prefix},
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    resp_data = IngestionKeyResponse.model_validate(key).model_dump()
    resp_data["raw_key"] = raw_key
    return {
        "data": resp_data,
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.delete(
    "/ingestion-keys/{key_id}",
    response_model=Dict[str, Any],
    summary="Revoke and delete ingestion key",
)
async def delete_ingestion_key(
    key_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Revoke and permanently delete ingestion key."""
    res = await db.execute(select(IngestionKey).where(IngestionKey.id == key_id))
    key = res.scalars().first()
    if not key:
        raise NotFoundError("Ingestion key not found.")

    await verify_project_access(key.project_id, current_user, db)

    audit = AuditLog(
        workspace_id=key.workspace_id,
        actor_id=current_user.id,
        action="ingestion_key.delete",
        resource_type="ingestion_key",
        resource_id=str(key.id),
        metadata_json={"key_name": key.name, "prefix": key.key_prefix},
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.delete(key)
    await db.commit()

    return {
        "data": {"deleted": True, "key_id": str(key_id)},
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
