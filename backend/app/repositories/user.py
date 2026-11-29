"""User and Session repositories for identity and authentication."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, Sequence
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Session, User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Data access repository for users."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(User, session)

    async def get_by_email(self, email: str) -> Optional[User]:
        """Fetch user by case-insensitive normalized email."""
        result = await self.session.execute(
            select(User).where(User.email == email.strip().lower())
        )
        return result.scalars().first()

    async def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str = "",
        is_active: bool = True,
        is_superuser: bool = False,
    ) -> User:
        """Create a new user with normalized email."""
        return await self.create(
            email=email.strip().lower(),
            password_hash=password_hash,
            full_name=full_name,
            is_active=is_active,
            is_superuser=is_superuser,
        )


class SessionRepository(BaseRepository[Session]):
    """Data access repository for user sessions."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Session, session)

    async def get_by_token_hash(self, token_hash: str) -> Optional[Session]:
        """Fetch active session by hashed token."""
        result = await self.session.execute(
            select(Session).where(Session.session_token_hash == token_hash)
        )
        return result.scalars().first()

    async def list_active_for_user(self, user_id: uuid.UUID) -> Sequence[Session]:
        """List unexpired, unrevoked sessions for a user."""
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(Session).where(
                Session.user_id == user_id,
                Session.revoked_at.is_(None),
                Session.expires_at > now,
            )
        )
        return result.scalars().all()

    async def revoke_session(self, session_id: uuid.UUID) -> bool:
        """Mark a session revoked immediately."""
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            update(Session)
            .where(Session.id == session_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self.session.flush()
        return (result.rowcount or 0) > 0

    async def revoke_all_user_sessions(self, user_id: uuid.UUID) -> int:
        """Revoke all sessions for a user (e.g. on password change)."""
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            update(Session)
            .where(Session.user_id == user_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self.session.flush()
        return result.rowcount or 0
