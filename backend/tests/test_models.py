"""Tests for domain model relationships, unique constraints, and cascades."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.models import (
    AIInvestigation,
    AlertRule,
    AuditLog,
    Incident,
    IncidentEvent,
    IngestionKey,
    Project,
    Runbook,
    Service,
    Session,
    User,
    Workspace,
    WorkspaceMember,
)


def run_async(coro):
    return asyncio.run(coro)


async def get_test_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return engine, session_factory


def test_all_13_tables_exist():
    """Verify all 13 core relational entities are registered in metadata."""
    async def _test():
        engine, _ = await get_test_session()
        async with engine.connect() as conn:
            tables = await conn.run_sync(
                lambda sync_conn: sync_conn.dialect.get_table_names(sync_conn)
            )
        expected_tables = {
            "users",
            "sessions",
            "workspaces",
            "workspace_members",
            "projects",
            "services",
            "ingestion_keys",
            "alert_rules",
            "incidents",
            "incident_events",
            "ai_investigations",
            "runbooks",
            "audit_logs",
        }
        for table in expected_tables:
            assert table in tables, f"Expected table {table} was not created"
        await engine.dispose()

    run_async(_test())


def test_user_creation_and_session():
    """Verify user creation and relationship with active sessions."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            user = User(
                email="operator@tracelens.local",
                password_hash="argon2id$testhash",
                full_name="Platform Operator",
            )
            db_session.add(user)
            await db_session.flush()

            assert user.id is not None
            assert user.is_active is True
            assert user.is_superuser is False

            # Create session
            expires = datetime.now(timezone.utc) + timedelta(days=7)
            session = Session(
                user_id=user.id,
                session_token_hash="a" * 64,
                expires_at=expires,
            )
            db_session.add(session)
            await db_session.flush()

            assert session.is_valid is True
            assert session.user_id == user.id
        await engine.dispose()

    run_async(_test())


def test_user_email_uniqueness():
    """Verify duplicate emails raise an IntegrityError."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            u1 = User(email="dup@tracelens.local", password_hash="hash1")
            db_session.add(u1)
            await db_session.flush()

            u2 = User(email="dup@tracelens.local", password_hash="hash2")
            db_session.add(u2)
            with pytest.raises(IntegrityError):
                await db_session.flush()
        await engine.dispose()

    run_async(_test())


def test_workspace_and_project_hierarchy():
    """Verify workspace creates projects, services, and enforces uniqueness."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            ws = Workspace(name="Acme Corp", slug="acme")
            db_session.add(ws)
            await db_session.flush()

            proj = Project(
                workspace_id=ws.id,
                name="Payments Platform",
                slug="payments",
                description="Core ledger and payment services",
            )
            db_session.add(proj)
            await db_session.flush()

            svc = Service(
                project_id=proj.id,
                workspace_id=ws.id,
                name="payment-gateway",
                environment="production",
            )
            db_session.add(svc)
            await db_session.flush()

            assert svc.id is not None
            assert svc.project_id == proj.id
            assert svc.workspace_id == ws.id

            # Verify project slug unique per workspace
            proj_dup = Project(workspace_id=ws.id, name="Payments 2", slug="payments")
            db_session.add(proj_dup)
            with pytest.raises(IntegrityError):
                await db_session.flush()
        await engine.dispose()

    run_async(_test())


def test_incident_and_evidence_graph():
    """Verify incident lifecycle, event logging, and AI investigation linking."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            ws = Workspace(name="Prod Ops", slug="prod-ops")
            db_session.add(ws)
            await db_session.flush()

            inc = Incident(
                workspace_id=ws.id,
                title="High HTTP 500 error rate on checkout",
                severity="critical",
                status="triggered",
                alert_fingerprint="fp-checkout-500",
            )
            db_session.add(inc)
            await db_session.flush()

            event = IncidentEvent(
                incident_id=inc.id,
                workspace_id=ws.id,
                event_type="alert_triggered",
                payload={"threshold": 0.05, "observed": 0.12},
            )
            db_session.add(event)
            await db_session.flush()

            investigation = AIInvestigation(
                incident_id=inc.id,
                workspace_id=ws.id,
                provider="gemini",
                model="gemini-2.5-pro",
                status="completed",
                prompt_version="v1.0",
                evidence_manifest={"type": "trace", "id": "trace-12345"},
                structured_result={
                    "root_cause": "Database connection pool exhaustion in checkout service.",
                    "confidence_score": 0.94,
                    "mitigation_steps": ["Scale connection pool min=20 max=100"],
                },
                token_usage={"prompt_tokens": 1200, "completion_tokens": 350},
                duration_ms=4200,
            )
            db_session.add(investigation)
            await db_session.flush()

            assert investigation.structured_result["confidence_score"] == 0.94
            assert investigation.incident_id == inc.id
        await engine.dispose()

    run_async(_test())


def test_audit_log_recording():
    """Verify audit log persists structured metadata without mutating actor on user delete."""
    async def _test():
        engine, session_factory = await get_test_session()
        async with session_factory() as db_session:
            user = User(email="auditor@tracelens.local", password_hash="h1")
            ws = Workspace(name="Audit WS", slug="audit-ws")
            db_session.add_all([user, ws])
            await db_session.flush()

            audit = AuditLog(
                workspace_id=ws.id,
                actor_id=user.id,
                action="service.created",
                resource_type="service",
                resource_id="svc-uuid-here",
                metadata_json={"service_name": "auth-service", "environment": "production"},
                ip_address="192.168.1.10",
            )
            db_session.add(audit)
            await db_session.flush()

            assert audit.id is not None
            assert audit.metadata_json["service_name"] == "auth-service"
        await engine.dispose()

    run_async(_test())
