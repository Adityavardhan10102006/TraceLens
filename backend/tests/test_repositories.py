"""Tests for repository layer and tenant isolation guarantees."""

import asyncio
import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.repositories.incident import IncidentRepository
from app.repositories.user import SessionRepository, UserRepository
from app.repositories.workspace import (
    IngestionKeyRepository,
    ProjectRepository,
    ServiceRepository,
    WorkspaceRepository,
)


def run_async(coro):
    return asyncio.run(coro)


async def get_test_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return engine, session_factory


def test_user_repository_crud():
    """Test user repository creation, retrieval, and email normalization."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            user_repo = UserRepository(db_session)

            created = await user_repo.create_user(
                email="  DevOps@TraceLens.Local  ",
                password_hash="argon2id$hashed",
                full_name="Lead Engineer",
            )
            assert created.id is not None
            assert created.email == "devops@tracelens.local"

            fetched = await user_repo.get_by_email("devops@tracelens.local")
            assert fetched is not None
            assert fetched.id == created.id
        await engine.dispose()

    run_async(_test())


def test_tenant_isolation_enforcement():
    """Verify that tenant repositories strictly isolate records between workspaces."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            ws_repo = WorkspaceRepository(db_session)
            proj_repo = ProjectRepository(db_session)

            # Setup two distinct workspaces
            ws_a = await ws_repo.create(name="Tenant Alpha", slug="alpha")
            ws_b = await ws_repo.create(name="Tenant Beta", slug="beta")

            # Create project in Tenant Alpha
            proj_a = await proj_repo.create_in_workspace(
                workspace_id=ws_a.id,
                name="Alpha Ingest",
                slug="alpha-ingest",
                description="Ingestion worker",
            )

            # Verify Tenant Alpha can fetch its project
            found_a = await proj_repo.get_by_id_in_workspace(proj_a.id, ws_a.id)
            assert found_a is not None
            assert found_a.name == "Alpha Ingest"

            # CRITICAL: Verify Tenant Beta CANNOT fetch Tenant Alpha's project
            leak_check = await proj_repo.get_by_id_in_workspace(proj_a.id, ws_b.id)
            assert leak_check is None, "Tenant isolation failure: Tenant Beta accessed Tenant Alpha project"

            # Verify listing is tenant-scoped
            list_b = await proj_repo.list_by_workspace(ws_b.id)
            assert len(list_b) == 0

            list_a = await proj_repo.list_by_workspace(ws_a.id)
            assert len(list_a) == 1
            assert list_a[0].id == proj_a.id

            # Verify cross-tenant delete is rejected
            deleted = await proj_repo.delete_in_workspace(proj_a.id, ws_b.id)
            assert deleted is False
            # Ensure it was not deleted in ws_a
            still_exists = await proj_repo.get_by_id_in_workspace(proj_a.id, ws_a.id)
            assert still_exists is not None
        await engine.dispose()

    run_async(_test())


def test_incident_repository_lifecycle():
    """Test incident creation, deduplication by fingerprint, and state transitions."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            ws_repo = WorkspaceRepository(db_session)
            user_repo = UserRepository(db_session)
            inc_repo = IncidentRepository(db_session)

            ws = await ws_repo.create(name="SRE Ops", slug="sre-ops")
            user = await user_repo.create_user(email="oncall@tracelens.local", password_hash="pwd")

            # 1. Trigger incident
            incident = await inc_repo.create_in_workspace(
                workspace_id=ws.id,
                title="High Memory Usage in Redis cache",
                severity="high",
                status="triggered",
                alert_fingerprint="fp-redis-mem-90",
            )
            assert incident.status == "triggered"

            # 2. Check fingerprint dedup lookup
            active = await inc_repo.get_active_by_fingerprint(ws.id, "fp-redis-mem-90")
            assert active is not None
            assert active.id == incident.id

            # 3. Acknowledge incident
            ack = await inc_repo.acknowledge_incident(incident.id, ws.id, user.id)
            assert ack is not None
            assert ack.status == "acknowledged"
            assert ack.acknowledged_at is not None
            assert ack.assigned_to == user.id

            # 4. Resolve incident
            res = await inc_repo.resolve_incident(incident.id, ws.id)
            assert res is not None
            assert res.status == "resolved"
            assert res.resolved_at is not None

            # After resolve, fingerprint should not match active
            active_after = await inc_repo.get_active_by_fingerprint(ws.id, "fp-redis-mem-90")
            assert active_after is None
        await engine.dispose()

    run_async(_test())
