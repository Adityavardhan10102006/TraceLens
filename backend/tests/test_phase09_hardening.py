"""Phase 09 Production Readiness, Security & Distributed Locking Tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional
import uuid

import pytest
from starlette.testclient import TestClient

from app.api.deps import SESSION_COOKIE_NAME
from app.core.clickhouse import ClickHouseTelemetryClient
from app.core.config import Settings
from app.core.errors import DatabaseUnavailableError
from app.core.locks import AsyncRedisClient, RedisUnavailableError
from app.core.rate_limit import auth_rate_limiter, ingestion_rate_limiter
from app.main import create_app


def _make_settings(env: str = "test", **overrides) -> Settings:
    base = dict(
        TRACELENS_ENV=env,
        TRACELENS_DEBUG=(env != "production"),
        TRACELENS_APP_NAME="TraceLens Hardening Test",
        TRACELENS_SECRET_KEY="test-secret-key-at-least-32-chars-long!",
        TRACELENS_CORS_ORIGINS=["http://testserver", "http://localhost:3000"],
        TRACELENS_LOG_LEVEL="DEBUG",
        TRACELENS_LOG_FORMAT="console",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        CLICKHOUSE_HOST="127.0.0.1",
        CLICKHOUSE_PORT=59991,  # Guaranteed closed port
        REDIS_URL="redis://127.0.0.1:59992/0",
        TRACELENS_AI_ENABLED=False,
    )
    base.update(overrides)
    return Settings(**base)


def test_ingestion_payload_size_limit_returns_413(monkeypatch: pytest.MonkeyPatch) -> None:
    """Middleware rejects oversized /api/v1/ingest payloads with HTTP 413 before parsing."""
    small_limit_settings = _make_settings(TRACELENS_INGESTION_MAX_BODY_BYTES=128)
    monkeypatch.setattr("app.api.middleware.get_settings", lambda: small_limit_settings)
    app = create_app(settings=small_limit_settings)

    with TestClient(app, base_url="http://testserver") as test_client:
        oversized_body = '{"logs": [{"body": "' + ("x" * 256) + '"}]}'
        resp = test_client.post(
            "/api/v1/ingest/otlp",
            content=oversized_body,
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 413
        body = resp.json()
        assert body["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_csrf_origin_validation_blocks_cross_origin_cookie_mutation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cookie-authenticated state-changing requests from untrusted Origin are rejected with 403."""
    settings = _make_settings()
    monkeypatch.setattr("app.api.middleware.get_settings", lambda: settings)
    app = create_app(settings=settings)

    with TestClient(app, base_url="http://testserver") as test_client:
        test_client.cookies.set(SESSION_COOKIE_NAME, "dummy-session-token")
        resp = test_client.post(
            "/api/v1/auth/logout",
            headers={"Origin": "https://evil.example.com"},
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN"

        # Same-origin or Bearer-authenticated requests are not blocked by CSRF origin check
        resp_bearer = test_client.post(
            "/api/v1/auth/login",
            json={},
            headers={
                "Origin": "https://evil.example.com",
                "Authorization": "Bearer some-token",
            },
        )
        assert resp_bearer.status_code == 422


def test_auth_rate_limiter_enforces_429() -> None:
    """SlidingWindowRateLimiter raises RateLimitExceededError (429) once limit is exceeded."""
    auth_rate_limiter.reset()
    try:
        for _ in range(30):
            auth_rate_limiter.check("login:192.0.2.10")
        from app.core.errors import RateLimitExceededError

        with pytest.raises(RateLimitExceededError) as exc_info:
            auth_rate_limiter.check("login:192.0.2.10")
        assert exc_info.value.status_code == 429
    finally:
        auth_rate_limiter.reset()
        ingestion_rate_limiter.reset()


def test_clickhouse_production_fails_loudly_without_memory_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In production, unreachable ClickHouse must raise DatabaseUnavailableError, never fall back."""
    prod_settings = _make_settings(env="production")
    monkeypatch.setattr("app.core.clickhouse.get_settings", lambda: prod_settings)
    client = ClickHouseTelemetryClient()

    async def _run() -> None:
        with pytest.raises(DatabaseUnavailableError):
            await client.insert_logs([
                {
                    "timestamp": datetime.now(timezone.utc),
                    "ingested_at": datetime.now(timezone.utc),
                    "workspace_id": str(uuid.uuid4()),
                    "project_id": str(uuid.uuid4()),
                    "service_id": str(uuid.uuid4()),
                    "service_name": "api",
                    "severity_text": "ERROR",
                    "severity_number": 17,
                    "body": "db down",
                    "trace_id": "",
                    "span_id": "",
                    "resource_attributes": {},
                    "log_attributes": {},
                }
            ])

        with pytest.raises(DatabaseUnavailableError):
            await client.query_json("SELECT 1")

    asyncio.run(_run())


def test_readyz_reports_degraded_in_test_and_503_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/readyz probes real backing stores and returns 503 in production when unreachable."""
    test_cfg = _make_settings(env="test")
    monkeypatch.setattr("app.api.health.get_settings", lambda: test_cfg)
    monkeypatch.setattr("app.core.clickhouse.get_settings", lambda: test_cfg)

    async def _healthy_pg(_settings=None):
        return {"status": "healthy", "message": "Connected", "latency_ms": 1.0}

    monkeypatch.setattr("app.api.health.check_database_health", _healthy_pg)

    app_test = create_app(settings=test_cfg)
    with TestClient(app_test, base_url="http://testserver") as c:
        r = c.get("/readyz")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ready"
        assert data["components"]["postgres"]["status"] == "healthy"
        assert data["components"]["clickhouse"]["status"] == "degraded"
        assert data["components"]["redis"]["status"] == "degraded"

    prod_cfg = _make_settings(env="production")
    monkeypatch.setattr("app.api.health.get_settings", lambda: prod_cfg)
    monkeypatch.setattr("app.core.clickhouse.get_settings", lambda: prod_cfg)

    app_prod = create_app(settings=prod_cfg)
    with TestClient(app_prod, base_url="http://testserver") as c:
        r_prod = c.get("/readyz")
        assert r_prod.status_code == 503
        data_prod = r_prod.json()
        assert data_prod["status"] == "unready"
        assert data_prod["components"]["clickhouse"]["status"] == "unhealthy"
        assert data_prod["components"]["redis"]["status"] == "unhealthy"


class _MiniRespRedisServer:
    """Minimal in-process asyncio RESP2 TCP server supporting PING, SET NX PX, and Lua release."""

    def __init__(self) -> None:
        self.store: Dict[str, str] = {}
        self.server: Optional[asyncio.AbstractServer] = None
        self.port: int = 0

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        sock = self.server.sockets[0]
        self.port = sock.getsockname()[1]
        return self.port

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _read_command(self, reader: asyncio.StreamReader) -> Optional[list[str]]:
        line = await reader.readline()
        if not line:
            return None
        if not line.startswith(b"*"):
            return None
        count = int(line[1:].strip())
        args: list[str] = []
        for _ in range(count):
            bulk_hdr = await reader.readline()
            length = int(bulk_hdr[1:].strip())
            payload = await reader.readexactly(length)
            await reader.readexactly(2)  # CRLF
            args.append(payload.decode("utf-8"))
        return args

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            while True:
                args = await self._read_command(reader)
                if args is None:
                    break
                cmd = args[0].upper()
                if cmd == "PING":
                    writer.write(b"+PONG\r\n")
                elif cmd == "SET" and len(args) >= 4 and "NX" in args:
                    key, val = args[1], args[2]
                    if key in self.store:
                        writer.write(b"$-1\r\n")
                    else:
                        self.store[key] = val
                        writer.write(b"+OK\r\n")
                elif cmd == "EVAL" and len(args) >= 5:
                    key, expected = args[3], args[4]
                    if self.store.get(key) == expected:
                        del self.store[key]
                        writer.write(b":1\r\n")
                    else:
                        writer.write(b":0\r\n")
                else:
                    writer.write(b"-ERR unsupported\r\n")
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()


def test_redis_distributed_lock_acquisition_contention_and_atomic_release() -> None:
    """AsyncRedisClient acquires lock, blocks second worker, and releases only on token match."""
    async def _run() -> None:
        srv = _MiniRespRedisServer()
        port = await srv.start()
        try:
            settings = _make_settings(REDIS_URL=f"redis://127.0.0.1:{port}/0")
            redis_client = AsyncRedisClient(settings.redis_url)

            ping_ok, _, _ = await redis_client.ping()
            assert ping_ok is True

            token1 = await redis_client.acquire_lock("tracelens:lock:alert_rule:abc", ttl_ms=5000)
            assert token1 is not None

            # Contention: second acquisition on same key must return None
            token2 = await redis_client.acquire_lock("tracelens:lock:alert_rule:abc", ttl_ms=5000)
            assert token2 is None

            # Wrong token cannot release someone else's lock
            assert await redis_client.release_lock("tracelens:lock:alert_rule:abc", "wrong-token") is False

            # Correct token releases lock atomically
            assert await redis_client.release_lock("tracelens:lock:alert_rule:abc", token1) is True

            # Now a new worker can acquire it
            token3 = await redis_client.acquire_lock("tracelens:lock:alert_rule:abc", ttl_ms=5000)
            assert token3 is not None
            assert await redis_client.release_lock("tracelens:lock:alert_rule:abc", token3) is True
        finally:
            await srv.stop()

    asyncio.run(_run())
