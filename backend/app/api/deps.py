"""Authentication dependencies and session resolution."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, AuthorizationError
from app.core.security import hash_token
from app.models.user import Session, User
from app.repositories.user import SessionRepository, UserRepository

SESSION_COOKIE_NAME = "tracelens_session"


async def get_current_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Session:
    """Extract and validate the session token from the HttpOnly cookie or Authorization Bearer header."""
    raw_token: Optional[str] = request.cookies.get(SESSION_COOKIE_NAME)

    if not raw_token:
        # Fallback to Authorization: Bearer <token> for API clients
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            raw_token = auth_header[7:].strip()

    if not raw_token:
        raise AuthenticationError("Authentication required. No session cookie or token provided.")

    token_hash = hash_token(raw_token)
    session_repo = SessionRepository(db)
    session = await session_repo.get_by_token_hash(token_hash)

    if not session:
        raise AuthenticationError("Invalid or expired session token.")

    now = datetime.now(timezone.utc)
    if session.revoked_at is not None:
        raise AuthenticationError("Session has been revoked.")

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        raise AuthenticationError("Session has expired. Please log in again.")

    return session


async def get_current_user(
    session: Session = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Retrieve the authenticated user associated with the validated session."""
    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(session.user_id)

    if not user:
        raise AuthenticationError("User account associated with this session no longer exists.")

    if not user.is_active:
        raise AuthorizationError("Account is inactive or suspended.")

    return user
