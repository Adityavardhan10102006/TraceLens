"""Tests for Workspace Management, RBAC Enforcement, and Audit Logging."""

import asyncio
import uuid
import pytest
from httpx import AsyncClient, ASGITransport

from app.core.database import get_db
from app.main import create_app
from tests.conftest_db import DatabaseSessionHelper


def test_workspace_crud_and_rbac():
    """Verify workspace creation, member role hierarchy, and cross-tenant isolation."""
    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client_alice:
            # 1. Register Alice (Creator -> Owner)
            await client_alice.post("/api/v1/auth/register", json={
                "email": "alice@corp.com",
                "password": "Password123!",
                "full_name": "Alice Smith",
            })

            # Create Workspace A
            res_ws = await client_alice.post("/api/v1/workspaces", json={"name": "Alice Corp"})
            assert res_ws.status_code == 201
            ws_id = res_ws.json()["data"]["id"]
            assert res_ws.json()["data"]["current_user_role"] == "owner"

            # 2. Register Bob (Collaborator)
            async with AsyncClient(transport=transport, base_url="http://test") as client_bob:
                await client_bob.post("/api/v1/auth/register", json={
                    "email": "bob@corp.com",
                    "password": "Password123!",
                    "full_name": "Bob Jones",
                })

                # Bob tries to access Alice's workspace before being invited (Must be 403 Forbidden)
                res_leak = await client_bob.get(f"/api/v1/workspaces/{ws_id}")
                assert res_leak.status_code == 403

                # Alice invites Bob as "viewer"
                res_invite = await client_alice.post(
                    f"/api/v1/workspaces/{ws_id}/members",
                    json={"email": "bob@corp.com", "role": "viewer"},
                )
                assert res_invite.status_code == 201
                member_id = res_invite.json()["data"]["id"]

                # Now Bob CAN read workspace details as viewer
                res_bob_ok = await client_bob.get(f"/api/v1/workspaces/{ws_id}")
                assert res_bob_ok.status_code == 200
                assert res_bob_ok.json()["data"]["current_user_role"] == "viewer"

                # Viewer Bob CANNOT create projects (Requires Engineer or higher)
                res_bob_proj = await client_bob.post(
                    f"/api/v1/workspaces/{ws_id}/projects",
                    json={"name": "Bob Ingest"},
                )
                assert res_bob_proj.status_code == 403

                # Alice upgrades Bob to "engineer"
                res_upgrade = await client_alice.patch(
                    f"/api/v1/workspaces/{ws_id}/members/{member_id}",
                    json={"role": "engineer"},
                )
                assert res_upgrade.status_code == 200

                # Engineer Bob CAN now create projects
                res_bob_proj_ok = await client_bob.post(
                    f"/api/v1/workspaces/{ws_id}/projects",
                    json={"name": "Bob Ingest"},
                )
                assert res_bob_proj_ok.status_code == 201

        await ctx.close_db()

    asyncio.run(_test())
