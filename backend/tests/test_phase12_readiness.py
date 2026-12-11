"""Phase 12 Production Readiness, Worker Resilience & Secret-Leakage Tests."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.database import get_db
from app.core.locks import RedisUnavailableError
from app.core.rate_limit import auth_rate_limiter, ingestion_rate_limiter
from app.main import create_app
from app.models.incident import AlertRule
from app.services.alerting import AlertEvaluator
from tests.conftest_db import DatabaseSessionHelper


def test_worker_skips_alert_evaluation_in_production_when_redis_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In production, AlertEvaluator skips evaluation cycles when Redis is unreachable."""
    prod_settings = Settings(
        TRACELENS_ENV="production",
        TRACELENS_DEBUG=False,
        TRACELENS_SECRET_KEY="prod-secret-key-at-least-32-characters-long!",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        CLICKHOUSE_HOST="127.0.0.1",
        CLICKHOUSE_PORT=59991,
        REDIS_URL="redis://127.0.0.1:59992/0",
        TRACELENS_AI_ENABLED=False,
    )
    monkeypatch.setattr("app.services.alerting.get_settings", lambda: prod_settings)

    async def _fail_acquire(*_args, **_kwargs):
        raise RedisUnavailableError("Connection refused")

    monkeypatch.setattr("app.core.locks.AsyncRedisClient.acquire_lock", _fail_acquire)

    async def _run() -> None:
        ctx = DatabaseSessionHelper()
        await ctx.init_db()
        async with ctx.session_factory() as session:
            rule = AlertRule(
                workspace_id=uuid.uuid4(),
                project_id=uuid.uuid4(),
                name="Prod High Error Rate",
                metric_target="http_requests_total",
                aggregation="count",
                condition_operator=">",
                threshold=10.0,
                window_seconds=300,
                evaluation_interval_seconds=60,
                severity="high",
                is_enabled=True,
            )
            session.add(rule)
            await session.commit()

            results = await AlertEvaluator.evaluate_due_rules(session)
            # Must skip cycle rather than evaluating without distributed lock
            assert results == []

    asyncio.run(_run())


def test_error_responses_do_not_leak_secrets_or_stack_traces() -> None:
    """Unhandled or validation errors never expose TRACELENS_SECRET_KEY or raw stack traces."""
    auth_rate_limiter.reset()
    ingestion_rate_limiter.reset()

    async def _run() -> None:
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        secret = "super-sensitive-prod-secret-key-at-least-32-chars!"
        cfg = Settings(
            TRACELENS_ENV="production",
            TRACELENS_DEBUG=False,
            TRACELENS_SECRET_KEY=secret,
            DATABASE_URL="sqlite+aiosqlite:///:memory:",
            CLICKHOUSE_HOST="127.0.0.1",
            CLICKHOUSE_PORT=59991,
            REDIS_URL="redis://127.0.0.1:59992/0",
            TRACELENS_AI_ENABLED=False,
        )
        app = create_app(settings=cfg)
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://test") as client:
            res = await client.get("/api/v1/workspaces")
            assert res.status_code == 401
            text = res.text
            assert secret not in text
            assert "Traceback" not in text

    asyncio.run(_run())
