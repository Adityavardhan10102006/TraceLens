"""Repositories for Workspace, Project, Service, and IngestionKey entities."""

from __future__ import annotations

import hashlib
import uuid
from typing import Optional, Sequence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.workspace import (
    IngestionKey,
    Project,
    Service,
    Workspace,
    WorkspaceMember,
)
from app.repositories.base import BaseRepository, TenantScopedRepository


class WorkspaceRepository(BaseRepository[Workspace]):
    """Data access repository for workspaces (tenants)."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Workspace, session)

    async def get_by_slug(self, slug: str) -> Optional[Workspace]:
        """Fetch workspace by unique slug."""
        result = await self.session.execute(
            select(Workspace).where(Workspace.slug == slug)
        )
        return result.scalars().first()

    async def get_with_members(self, workspace_id: uuid.UUID) -> Optional[Workspace]:
        """Fetch workspace with eager-loaded membership list."""
        result = await self.session.execute(
            select(Workspace)
            .options(selectinload(Workspace.members).selectinload(WorkspaceMember.user))
            .where(Workspace.id == workspace_id)
        )
        return result.scalars().first()

    async def add_member(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str = "engineer",
    ) -> WorkspaceMember:
        """Add a user as a member of a workspace."""
        member = WorkspaceMember(
            workspace_id=workspace_id,
            user_id=user_id,
            role=role,
        )
        self.session.add(member)
        await self.session.flush()
        return member

    async def get_member(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Optional[WorkspaceMember]:
        """Fetch specific user membership record."""
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
        return result.scalars().first()


class ProjectRepository(TenantScopedRepository[Project]):
    """Data access repository for projects."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Project, session)

    async def get_by_slug(
        self,
        workspace_id: uuid.UUID,
        slug: str,
    ) -> Optional[Project]:
        """Fetch project by slug within a workspace."""
        result = await self.session.execute(
            select(Project).where(
                Project.workspace_id == workspace_id,
                Project.slug == slug,
            )
        )
        return result.scalars().first()


class ServiceRepository(TenantScopedRepository[Service]):
    """Data access repository for services."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Service, session)

    async def get_by_name_and_env(
        self,
        project_id: uuid.UUID,
        name: str,
        environment: str = "production",
    ) -> Optional[Service]:
        """Fetch service by name and environment within a project."""
        result = await self.session.execute(
            select(Service).where(
                Service.project_id == project_id,
                Service.name == name,
                Service.environment == environment,
            )
        )
        return result.scalars().first()


class IngestionKeyRepository(TenantScopedRepository[IngestionKey]):
    """Data access repository for telemetry ingestion keys."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(IngestionKey, session)

    async def get_by_key_hash(self, key_hash: str) -> Optional[IngestionKey]:
        """Look up ingestion key by SHA-256 hash for authentication."""
        result = await self.session.execute(
            select(IngestionKey).where(
                IngestionKey.key_hash == key_hash,
                IngestionKey.status == "active",
            )
        )
        return result.scalars().first()

    @staticmethod
    def hash_key(raw_key: str) -> str:
        """Compute SHA-256 hex digest for an ingestion key."""
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
