"""Phase 10 Native OTLP JSON Compatibility, Validation & Correlation Tests."""

from __future__ import annotations

import asyncio
import gzip
import json
import time

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.clickhouse import telemetry_client
from app.core.config import Settings
from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter, ingestion_rate_limiter
from app.main import create_app
from tests.conftest_db import DatabaseSessionHelper


def _now_ns() -> int:
    return int(time.time() * 1_000_000_000)


def test_native_otlp_json_logs_traces_metrics_and_correlation() -> None:
    """Verify standard OTLP JSON ingestion, gzip support, /v1/* aliases, and query correlation."""
    auth_rate_limiter.reset()
    ingestion_rate_limiter.reset()

    async def _run() -> None:
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        telemetry_client._in_memory_records["telemetry_logs"].clear()
        telemetry_client._in_memory_records["telemetry_spans"].clear()
        telemetry_client._in_memory_records["telemetry_metrics"].clear()

        now_ns = _now_ns()
        trace_id = "0af7651916cd43dd8448eb211c80319c"
        root_span_id = "b7ad6b7169203331"
        child_span_id = "00f067aa0ba902b7"

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://test") as client:
            # Setup Tenant A & Project A
            await client.post("/api/v1/auth/register", json={
                "email": "otlp-a@tracelens.local",
                "password": "Password123!",
                "full_name": "OTLP User A",
            })
            ws_a = (await client.post("/api/v1/workspaces", json={"name": "WS Alpha"})).json()["data"]["id"]
            proj_a = (await client.post(
                f"/api/v1/workspaces/{ws_a}/projects",
                json={"name": "Orders Alpha"},
            )).json()["data"]["id"]
            key_a = (await client.post(
                f"/api/v1/projects/{proj_a}/ingestion-keys",
                json={"name": "Collector Alpha"},
            )).json()["data"]["raw_key"]

            # 1. Standard OTLP JSON traces -> /api/v1/ingest/v1/traces (gzipped)
            otlp_traces = {
                "resourceSpans": [
                    {
                        "resource": {
                            "attributes": [
                                {"key": "service.name", "value": {"stringValue": "api-gateway"}},
                                {"key": "deployment.environment", "value": {"stringValue": "production"}},
                            ]
                        },
                        "scopeSpans": [
                            {
                                "scope": {"name": "tracelens.sample", "version": "1.0.0"},
                                "spans": [
                                    {
                                        "traceId": trace_id,
                                        "spanId": root_span_id,
                                        "parentSpanId": "",
                                        "name": "POST /api/orders",
                                        "startTimeUnixNano": str(now_ns - 50_000_000),
                                        "endTimeUnixNano": str(now_ns),
                                        "status": {"code": "STATUS_CODE_ERROR", "message": "HTTP 500"},
                                        "attributes": [
                                            {"key": "http.status_code", "value": {"intValue": "500"}},
                                        ],
                                    },
                                    {
                                        "traceId": trace_id,
                                        "spanId": child_span_id,
                                        "parentSpanId": root_span_id,
                                        "name": "PaymentService.charge",
                                        "startTimeUnixNano": str(now_ns - 40_000_000),
                                        "endTimeUnixNano": str(now_ns - 10_000_000),
                                        "status": {"code": 2},
                                    },
                                ],
                            }
                        ],
                    }
                ]
            }
            gz_traces = gzip.compress(json.dumps(otlp_traces).encode("utf-8"))
            res_traces = await client.post(
                "/api/v1/ingest/v1/traces",
                content=gz_traces,
                headers={
                    "X-TraceLens-Key": key_a,
                    "Content-Type": "application/json",
                    "Content-Encoding": "gzip",
                },
            )
            assert res_traces.status_code == 202
            assert res_traces.json()["data"]["spans_count"] == 2

            # 2. Standard OTLP JSON logs (including missing resource attributes) -> /v1/logs
            otlp_logs = {
                "resourceLogs": [
                    {
                        "resource": {
                            "attributes": [
                                {"key": "service.name", "value": {"stringValue": "payment-service"}}
                            ]
                        },
                        "scopeLogs": [
                            {
                                "logRecords": [
                                    {
                                        "timeUnixNano": str(now_ns - 20_000_000),
                                        "severityNumber": 17,
                                        "severityText": "ERROR",
                                        "body": {"stringValue": "Upstream gateway returned 502"},
                                        "traceId": trace_id,
                                        "spanId": child_span_id,
                                    }
                                ]
                            }
                        ],
                    },
                    {
                        # Missing resource attributes must default cleanly to unknown-service
                        "scopeLogs": [
                            {
                                "logRecords": [
                                    {
                                        "timeUnixNano": str(now_ns - 15_000_000),
                                        "severityText": "INFO",
                                        "body": {"stringValue": "Heartbeat without resource"},
                                    }
                                ]
                            }
                        ]
                    },
                ]
            }
            res_logs = await client.post(
                "/api/v1/ingest/v1/logs",
                json=otlp_logs,
                headers={"X-TraceLens-Key": key_a},
            )
            assert res_logs.status_code == 202
            assert res_logs.json()["data"]["logs_count"] == 2

            # 3. Standard OTLP JSON metrics (gauge, monotonic sum, histogram) -> /v1/metrics
            otlp_metrics = {
                "resourceMetrics": [
                    {
                        "resource": {
                            "attributes": [
                                {"key": "service.name", "value": {"stringValue": "api-gateway"}}
                            ]
                        },
                        "scopeMetrics": [
                            {
                                "metrics": [
                                    {
                                        "name": "http_active_connections",
                                        "unit": "1",
                                        "gauge": {
                                            "dataPoints": [
                                                {"timeUnixNano": str(now_ns), "asInt": "14"}
                                            ]
                                        },
                                    },
                                    {
                                        "name": "http_requests_total",
                                        "unit": "1",
                                        "sum": {
                                            "isMonotonic": True,
                                            "dataPoints": [
                                                {"timeUnixNano": str(now_ns), "asDouble": 1.0}
                                            ],
                                        },
                                    },
                                    {
                                        "name": "http_request_duration_ms",
                                        "unit": "ms",
                                        "histogram": {
                                            "dataPoints": [
                                                {
                                                    "timeUnixNano": str(now_ns),
                                                    "count": "2",
                                                    "sum": 500.0,
                                                }
                                            ]
                                        },
                                    },
                                ]
                            }
                        ],
                    }
                ]
            }
            res_metrics = await client.post(
                "/api/v1/ingest/v1/metrics",
                json=otlp_metrics,
                headers={"X-TraceLens-Key": key_a},
            )
            assert res_metrics.status_code == 202
            assert res_metrics.json()["data"]["metrics_count"] == 3

            # 4. Backward compatibility: normalized TraceLens JSON on /api/v1/ingest/otlp
            res_legacy = await client.post(
                "/api/v1/ingest/otlp",
                json={
                    "logs": [{"body": "Legacy normalized log", "service_name": "legacy-svc"}],
                },
                headers={"X-TraceLens-Key": key_a},
            )
            assert res_legacy.status_code == 202
            assert res_legacy.json()["data"]["logs_count"] == 1

            # 5. Query Logs, Traces, Trace Detail + Correlated Logs, and Metrics
            q_logs = await client.get(f"/api/v1/projects/{proj_a}/logs")
            assert q_logs.status_code == 200
            assert len(q_logs.json()["data"]["items"]) == 3

            q_traces = await client.get(f"/api/v1/projects/{proj_a}/traces")
            assert q_traces.status_code == 200
            assert len(q_traces.json()["data"]["items"]) == 1

            q_detail = await client.get(f"/api/v1/projects/{proj_a}/traces/{trace_id}")
            assert q_detail.status_code == 200
            detail_data = q_detail.json()["data"]
            assert len(detail_data["spans"]) == 2
            assert len(detail_data["correlated_logs"]) == 1
            assert detail_data["correlated_logs"][0]["body"] == "Upstream gateway returned 502"

            q_metrics = await client.get(
                f"/api/v1/projects/{proj_a}/metrics/query",
                params={"metric_name": "http_request_duration_ms", "agg": "avg"},
            )
            assert q_metrics.status_code == 200
            series = q_metrics.json()["data"]["series"]
            assert len(series) >= 1
            assert len(series[0]["values"]) >= 1
            assert series[0]["values"][0]["value"] == pytest.approx(250.0)

            # 6. Tenant isolation: register User B and verify zero access to Project A
            await client.post("/api/v1/auth/register", json={
                "email": "otlp-b@tracelens.local",
                "password": "Password123!",
                "full_name": "OTLP User B",
            })
            forbidden_logs = await client.get(f"/api/v1/projects/{proj_a}/logs")
            assert forbidden_logs.status_code == 403
            forbidden_trace = await client.get(f"/api/v1/projects/{proj_a}/traces/{trace_id}")
            assert forbidden_trace.status_code == 403

    asyncio.run(_run())


def test_otlp_validation_rejects_malformed_payloads() -> None:
    """Verify invalid traceIds, negative durations, non-numeric metrics, and bad JSON return 422."""
    auth_rate_limiter.reset()
    ingestion_rate_limiter.reset()

    async def _run() -> None:
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://test") as client:
            await client.post("/api/v1/auth/register", json={
                "email": "otlp-val@tracelens.local",
                "password": "Password123!",
                "full_name": "Validator",
            })
            ws_id = (await client.post("/api/v1/workspaces", json={"name": "Val WS"})).json()["data"]["id"]
            proj_id = (await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "Val Proj"},
            )).json()["data"]["id"]
            raw_key = (await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Val Key"},
            )).json()["data"]["raw_key"]

            # 1. Invalid hex traceId
            r1 = await client.post(
                "/api/v1/ingest/otlp",
                json={
                    "resourceSpans": [{
                        "scopeSpans": [{
                            "spans": [{
                                "traceId": "not-a-valid-hex-trace-id",
                                "spanId": "b7ad6b7169203331",
                                "name": "bad-span",
                                "startTimeUnixNano": "1700000000000000000",
                                "endTimeUnixNano": "1700000001000000000",
                            }]
                        }]
                    }]
                },
                headers={"X-TraceLens-Key": raw_key},
            )
            assert r1.status_code == 422

            # 2. Negative span duration
            r2 = await client.post(
                "/api/v1/ingest/otlp",
                json={
                    "resourceSpans": [{
                        "scopeSpans": [{
                            "spans": [{
                                "traceId": "0af7651916cd43dd8448eb211c80319c",
                                "spanId": "b7ad6b7169203331",
                                "name": "backwards-span",
                                "startTimeUnixNano": "1700000005000000000",
                                "endTimeUnixNano": "1700000001000000000",
                            }]
                        }]
                    }]
                },
                headers={"X-TraceLens-Key": raw_key},
            )
            assert r2.status_code == 422

            # 3. Non-numeric metric value
            r3 = await client.post(
                "/api/v1/ingest/otlp",
                json={
                    "resourceMetrics": [{
                        "scopeMetrics": [{
                            "metrics": [{
                                "name": "bad_metric",
                                "gauge": {"dataPoints": [{"asDouble": "not-a-number"}]},
                            }]
                        }]
                    }]
                },
                headers={"X-TraceLens-Key": raw_key},
            )
            assert r3.status_code == 422

            # 4. Malformed raw JSON
            r4 = await client.post(
                "/api/v1/ingest/otlp",
                content="{bad json",
                headers={"X-TraceLens-Key": raw_key, "Content-Type": "application/json"},
            )
            assert r4.status_code == 422

            # 5. Missing ingestion key -> 401
            r5 = await client.post("/api/v1/ingest/otlp", json={"resourceLogs": []})
            assert r5.status_code == 401

    asyncio.run(_run())


def test_otlp_production_clickhouse_unavailable_returns_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In production, unreachable ClickHouse returns HTTP 503 instead of silent memory fallback."""
    auth_rate_limiter.reset()
    ingestion_rate_limiter.reset()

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
    monkeypatch.setattr("app.core.clickhouse.get_settings", lambda: prod_settings)
    monkeypatch.setattr("app.api.middleware.get_settings", lambda: prod_settings)
    monkeypatch.setattr("app.api.auth.get_settings", lambda: prod_settings)

    async def _run() -> None:
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app(settings=prod_settings)
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://test") as client:
            await client.post("/api/v1/auth/register", json={
                "email": "otlp-prod@tracelens.local",
                "password": "Password123!",
                "full_name": "Prod User",
            })
            ws_id = (await client.post("/api/v1/workspaces", json={"name": "Prod WS"})).json()["data"]["id"]
            proj_id = (await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "Prod Proj"},
            )).json()["data"]["id"]
            raw_key = (await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Prod Key"},
            )).json()["data"]["raw_key"]

            res = await client.post(
                "/api/v1/ingest/v1/logs",
                json={
                    "resourceLogs": [{
                        "scopeLogs": [{
                            "logRecords": [{
                                "timeUnixNano": str(_now_ns()),
                                "severityText": "ERROR",
                                "body": {"stringValue": "Prod failure"},
                            }]
                        }]
                    }]
                },
                headers={"X-TraceLens-Key": raw_key},
            )
            assert res.status_code == 503

    asyncio.run(_run())
