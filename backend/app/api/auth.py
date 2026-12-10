"""Authentication API endpoints for TraceLens.

Handles:
- User registration
- User login (sets HttpOnly cookie)
- User logout (revokes active session and clears cookie)
- Current user profile (/auth/me)
- Session revocation
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SESSION_COOKIE_NAME, get_current_session, get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, ConflictError
from app.core.rate_limit import auth_rate_limiter, get_client_ip
from app.core.security import generate_session_token, hash_password, verify_password
from app.models.user import Session, User
from app.repositories.user import SessionRepository, UserRepository
from app.schemas.auth import SessionResponse, UserLoginRequest, UserRegisterRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: UserRegisterRequest,
    response: Response,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Register a new user with Argon2id password hashing and auto-login with session cookie."""
    auth_rate_limiter.check(f"register:{get_client_ip(request)}")
    user_repo = UserRepository(db)
    existing_user = await user_repo.get_by_email(payload.email)
    if existing_user:
        raise ConflictError(f"User with email '{payload.email}' already exists.")

    password_hash = hash_password(payload.password)
    user = await user_repo.create_user(
        email=payload.email,
        password_hash=password_hash,
        full_name=payload.full_name,
        is_active=True,
    )

    # Automatically create session
    raw_token, token_hash = generate_session_token()
    session_repo = SessionRepository(db)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    
    session = await session_repo.create(
        user_id=user.id,
        session_token_hash=token_hash,
        user_agent=request.headers.get("User-Agent", "")[:500],
        ip_address=request.client.host if request.client else None,
        expires_at=expires_at,
    )
    await db.commit()

    # Set secure HttpOnly cookie
    settings = get_settings()
    is_secure = settings.is_production
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=7 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        path="/",
    )

    return {
        "data": {
            "user": UserResponse.model_validate(user).model_dump(),
            "session_token": raw_token,
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/login",
    response_model=Dict[str, Any],
    summary="Authenticate user and issue session cookie",
)
async def login(
    payload: UserLoginRequest,
    response: Response,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Verify credentials and set secure HttpOnly session cookie."""
    auth_rate_limiter.check(f"login:{get_client_ip(request)}")
    user_repo = UserRepository(db)
    user = await user_repo.get_by_email(payload.email)

    # Use constant-time comparison failure to avoid email enumeration
    if not user or not verify_password(user.password_hash, payload.password):
        raise AuthenticationError("Invalid email or password.")

    if not user.is_active:
        raise AuthenticationError("Account is inactive or suspended.")

    raw_token, token_hash = generate_session_token()
    session_repo = SessionRepository(db)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    await session_repo.create(
        user_id=user.id,
        session_token_hash=token_hash,
        user_agent=request.headers.get("User-Agent", "")[:500],
        ip_address=request.client.host if request.client else None,
        expires_at=expires_at,
    )
    await db.commit()

    settings = get_settings()
    is_secure = settings.is_production
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=7 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        path="/",
    )

    return {
        "data": {
            "user": UserResponse.model_validate(user).model_dump(),
            "session_token": raw_token,
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/logout",
    response_model=Dict[str, Any],
    summary="Revoke active session and clear cookie",
)
async def logout(
    response: Response,
    request: Request,
    session: Session = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Revoke the current session in the database and clear the session cookie."""
    session_repo = SessionRepository(db)
    await session_repo.revoke_session(session.id)
    await db.commit()

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
    )

    return {
        "data": {"revoked": True, "session_id": str(session.id)},
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/me",
    response_model=Dict[str, Any],
    summary="Get current authenticated user",
)
async def get_me(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_current_session),
) -> Dict[str, Any]:
    """Return identity and session metadata for the currently authenticated caller."""
    return {
        "data": {
            "user": UserResponse.model_validate(user).model_dump(),
            "session_id": str(session.id),
            "expires_at": session.expires_at.isoformat(),
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
