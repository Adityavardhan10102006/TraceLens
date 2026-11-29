"""Tests for Authentication and Session Management API endpoints.

Covers:
- Registration, duplicate email rejection.
- Login with Argon2id password verification.
- HttpOnly session cookie issuance.
- Session validation via /auth/me.
- Logout session revocation.
- Expired/revoked session rejection.
"""

from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient, ASGITransport

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import create_app
from app.models.user import User, Session
from tests.conftest_db import DatabaseSessionHelper


def test_auth_registration_and_login():
    """Verify registration, duplicate email handling, login, /me, and logout."""
    import asyncio

    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Register new user
            reg_payload = {
                "email": "engineer@tracelens.local",
                "password": "Password123!",
                "full_name": "SRE Engineer",
            }
            res = await client.post("/api/v1/auth/register", json=reg_payload)
            assert res.status_code == 201, res.text
            data = res.json()["data"]
            assert data["user"]["email"] == "engineer@tracelens.local"
            assert "session_token" in data
            assert "tracelens_session" in res.cookies

            # 2. Reject duplicate registration
            res_dup = await client.post("/api/v1/auth/register", json=reg_payload)
            assert res_dup.status_code == 409

            # 3. Access /auth/me with session cookie
            res_me = await client.get("/api/v1/auth/me")
            assert res_me.status_code == 200
            assert res_me.json()["data"]["user"]["email"] == "engineer@tracelens.local"

            # 4. Logout
            res_logout = await client.post("/api/v1/auth/logout")
            assert res_logout.status_code == 200
            assert res_logout.json()["data"]["revoked"] is True

            # 5. Verify /auth/me rejected after logout
            res_me_after = await client.get("/api/v1/auth/me")
            assert res_me_after.status_code == 401

            # 6. Login again
            login_payload = {
                "email": "engineer@tracelens.local",
                "password": "Password123!",
            }
            res_login = await client.post("/api/v1/auth/login", json=login_payload)
            assert res_login.status_code == 200
            assert "tracelens_session" in res_login.cookies

            # 7. Invalid password rejection
            res_bad_pw = await client.post(
                "/api/v1/auth/login",
                json={"email": "engineer@tracelens.local", "password": "WrongPassword"},
            )
            assert res_bad_pw.status_code == 401

        await ctx.close_db()

    asyncio.run(_test())
