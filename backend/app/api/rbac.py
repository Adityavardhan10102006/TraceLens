"""Role-Based Access Control (RBAC) permission enforcement dependencies.

Permitted Roles:
- owner: Full control, delete workspace, manage billing/ownership, manage admins.
- admin: Manage members (engineers/viewers), manage projects, services, alert rules, ingestion keys.
- engineer: Create/edit alerts, services, investigate incidents, acknowledge/resolve.
- viewer: Read-only access to workspaces, services, telemetry, incidents.
"""

from __future__ import annotations

import re
import uuid
from typing import Callable, List, Optional

from fastapi import Depends, Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.errors import AuthorizationError, NotFoundError
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember

# Role hierarchy levels
ROLE_HIERARCHY = {
    "owner": 4,
    "admin": 3,
    "engineer": 2,
    "viewer": 1,
}


def slugify(text: str) -> str:
    """Normalize text into a URL-safe slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-")


async def get_workspace_membership(
    workspace_id: uuid.UUID = Path(..., description="Target Workspace UUID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMember:
    """Validate that the authenticated caller is a member of the workspace."""
    # First verify workspace exists
    ws_res = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = ws_res.scalars().first()
    if not workspace:
        raise NotFoundError("Workspace not found.")

    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == current_user.id,
        )
    )
    member = res.scalars().first()
    if not member:
        # Don't leak existence of private workspace to non-members
        raise AuthorizationError("Access denied. You are not a member of this workspace.")

    return member


def require_role(min_role: str) -> Callable:
    """Dependency factory checking that the caller meets or exceeds the minimum role requirement."""
    min_level = ROLE_HIERARCHY.get(min_role, 1)

    async def _role_checker(
        membership: WorkspaceMember = Depends(get_workspace_membership),
    ) -> WorkspaceMember:
        user_level = ROLE_HIERARCHY.get(membership.role, 0)
        if user_level < min_level:
            raise AuthorizationError(
                f"Insufficient privileges. Role '{min_role}' or higher required (current: '{membership.role}')."
            )
        return membership

    return _role_checker
