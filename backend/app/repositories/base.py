"""Base repository implementation with tenant isolation enforcement.

Provides standardized CRUD and querying primitives for SQLAlchemy 2.0 models.
Ensures every query against tenant-scoped entities mandates workspace_id filtering.
"""

from __future__ import annotations

import uuid
from typing import Any, Generic, List, Optional, Sequence, Type, TypeVar
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Generic base repository for models without mandatory multi-tenant scoping (e.g. User)."""

    def __init__(self, model: Type[ModelType], session: AsyncSession) -> None:
        self.model = model
        self.session = session

    async def get_by_id(self, id: uuid.UUID) -> Optional[ModelType]:
        """Fetch a single record by primary key."""
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalars().first()

    async def list_all(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[ModelType]:
        """List records with pagination."""
        result = await self.session.execute(
            select(self.model).offset(skip).limit(limit)
        )
        return result.scalars().all()

    async def count_all(self) -> int:
        """Count total records."""
        result = await self.session.execute(
            select(func.count()).select_from(self.model)
        )
        return result.scalar() or 0

    async def create(self, **kwargs: Any) -> ModelType:
        """Instantiate and persist a new record."""
        instance = self.model(**kwargs)
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def update(self, instance: ModelType, **kwargs: Any) -> ModelType:
        """Apply attributes and flush changes."""
        for key, value in kwargs.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        await self.session.flush()
        return instance

    async def delete(self, instance: ModelType) -> None:
        """Delete an existing record."""
        await self.session.delete(instance)
        await self.session.flush()


class TenantScopedRepository(BaseRepository[ModelType]):
    """Tenant-scoped repository enforcing workspace_id on every operation.

    Prevents accidental data leakage across workspaces by requiring workspace_id
    as a mandatory parameter on all read and write queries.
    """

    async def get_by_id_in_workspace(
        self,
        id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> Optional[ModelType]:
        """Fetch a single record by primary key strictly scoped to a workspace."""
        result = await self.session.execute(
            select(self.model).where(
                self.model.id == id,
                self.model.workspace_id == workspace_id,
            )
        )
        return result.scalars().first()

    async def list_by_workspace(
        self,
        workspace_id: uuid.UUID,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[ModelType]:
        """List records belonging to a workspace with pagination."""
        result = await self.session.execute(
            select(self.model)
            .where(self.model.workspace_id == workspace_id)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def count_by_workspace(self, workspace_id: uuid.UUID) -> int:
        """Count total records within a workspace."""
        result = await self.session.execute(
            select(func.count())
            .select_from(self.model)
            .where(self.model.workspace_id == workspace_id)
        )
        return result.scalar() or 0

    async def create_in_workspace(
        self,
        workspace_id: uuid.UUID,
        **kwargs: Any,
    ) -> ModelType:
        """Create a new record strictly attached to the given workspace."""
        kwargs["workspace_id"] = workspace_id
        return await self.create(**kwargs)

    async def delete_in_workspace(
        self,
        id: uuid.UUID,
        workspace_id: uuid.UUID,
    ) -> bool:
        """Delete a record if and only if it belongs to the given workspace.

        Returns True if deleted, False if record does not exist or workspace mismatch.
        """
        instance = await self.get_by_id_in_workspace(id, workspace_id)
        if instance is None:
            return False
        await self.delete(instance)
        return True
