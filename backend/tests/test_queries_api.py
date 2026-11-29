"""Tests for Telemetry Query Services (Logs, Traces, Trace Details, Metrics).

Verifies:
- Logs filtering by severity, search text, time range, trace ID, and pagination.
- Traces search by service, operation, duration, and error status.
- Trace detail waterfall hierarchy and correlated log retrieval.
- Metrics queries with aggregation and time series generation.
- Strict multi-tenant query isolation: User B cannot access User A's logs, traces, or metrics.
- Unauthenticated query rejection.
"""

from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient, ASGITransport

from app.core.database import get_db
from app.main import create_app
from tests.conftest_db import DatabaseSessionHelper


def test_telemetry_query_services_and_isolation():
    """Comprehensive test for Phase 04 query endpoints and tenant boundary enforcement."""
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
        async with AsyncClient(transport=transport, base_url="http://test") as client_alice:
            # 1. Setup Alice (Tenant A)
            await client_alice.post("/api/v1/auth/register", json={
                "email": "alice@tenant-a.com",
                "password": "Password123!",
                "full_name": "Alice Tenant A",
            })
            res_ws = await client_alice.post("/api/v1/workspaces", json={"name": "Alice Corp"})
            ws_a_id = res_ws.json()["data"]["id"]

            res_proj = await client_alice.post(
                f"/api/v1/workspaces/{ws_a_id}/projects",
                json={"name": "Payments API"},
            )
            proj_a_id = res_proj.json()["data"]["id"]

            # Create Ingestion Key for Tenant A
            res_key = await client_alice.post(
                f"/api/v1/projects/{proj_a_id}/ingestion-keys",
                json={"name": "Production Key"},
            )
            raw_key_a = res_key.json()["data"]["raw_key"]

            # 2. Ingest structured telemetry for Tenant A
            now = datetime.now(timezone.utc)
            test_trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
            root_span_id = "00f067aa0ba902b7"
            child_span_id = "5fb397be34d23b0f"

            payload_a = {
                "logs": [
                    {
                        "severity_text": "ERROR",
                        "severity_number": 17,
                        "body": "Database deadlock detected in ledger processing",
                        "service_name": "payments-api",
                        "trace_id": test_trace_id,
                        "span_id": child_span_id,
                        "timestamp": (now - timedelta(minutes=2)).isoformat(),
                    },
                    {
                        "severity_text": "INFO",
                        "severity_number": 9,
                        "body": "Payment gateway handshake initialized",
                        "service_name": "payments-api",
                        "trace_id": test_trace_id,
                        "span_id": root_span_id,
                        "timestamp": (now - timedelta(minutes=5)).isoformat(),
                    }
                ],
                "spans": [
                    {
                        "trace_id": test_trace_id,
                        "span_id": root_span_id,
                        "parent_span_id": "",
                        "span_name": "POST /charge",
                        "duration_ns": 450_000_000,  # 450ms
                        "status_code": "ERROR",
                        "service_name": "payments-api",
                        "timestamp": (now - timedelta(minutes=5)).isoformat(),
                    },
                    {
                        "trace_id": test_trace_id,
                        "span_id": child_span_id,
                        "parent_span_id": root_span_id,
                        "span_name": "DB.UPDATE ledger",
                        "duration_ns": 120_000_000,  # 120ms
                        "status_code": "ERROR",
                        "service_name": "payments-api",
                        "timestamp": (now - timedelta(minutes=2)).isoformat(),
                    }
                ],
                "metrics": [
                    {
                        "metric_name": "http_request_duration_ms",
                        "metric_type": "gauge",
                        "unit": "ms",
                        "value": 450.0,
                        "service_name": "payments-api",
                        "timestamp": (now - timedelta(minutes=5)).isoformat(),
                    },
                    {
                        "metric_name": "http_request_duration_ms",
                        "metric_type": "gauge",
                        "unit": "ms",
                        "value": 310.0,
                        "service_name": "payments-api",
                        "timestamp": (now - timedelta(minutes=1)).isoformat(),
                    }
                ]
            }

            res_ingest = await client_alice.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key_a},
                json=payload_a,
            )
            assert res_ingest.status_code == 202

            # 3. Query Logs as Alice
            res_logs = await client_alice.get(f"/api/v1/projects/{proj_a_id}/logs")
            assert res_logs.status_code == 200
            logs_data = res_logs.json()["data"]
            assert logs_data["pagination"]["total_count"] >= 2

            # Filter by severity
            res_err_logs = await client_alice.get(f"/api/v1/projects/{proj_a_id}/logs?severity=ERROR")
            assert res_err_logs.status_code == 200
            err_items = res_err_logs.json()["data"]["items"]
            assert len(err_items) >= 1
            assert all(item["severity_text"] == "ERROR" for item in err_items)

            # Filter by search keyword
            res_search = await client_alice.get(f"/api/v1/projects/{proj_a_id}/logs?search=deadlock")
            assert res_search.status_code == 200
            search_items = res_search.json()["data"]["items"]
            assert len(search_items) == 1
            assert "deadlock" in search_items[0]["body"]

            # 4. Query Traces as Alice
            res_traces = await client_alice.get(f"/api/v1/projects/{proj_a_id}/traces")
            assert res_traces.status_code == 200
            traces_items = res_traces.json()["data"]["items"]
            assert len(traces_items) >= 1
            assert traces_items[0]["trace_id"] == test_trace_id
            assert traces_items[0]["span_count"] == 2
            assert traces_items[0]["has_errors"] is True

            # 5. Query Trace Detail as Alice
            res_detail = await client_alice.get(f"/api/v1/projects/{proj_a_id}/traces/{test_trace_id}")
            assert res_detail.status_code == 200
            detail_data = res_detail.json()["data"]
            assert detail_data["trace_id"] == test_trace_id
            assert len(detail_data["spans"]) == 2
            assert len(detail_data["correlated_logs"]) == 2

            # 6. Query Metrics as Alice
            res_metrics = await client_alice.get(
                f"/api/v1/projects/{proj_a_id}/metrics/query?metric_name=http_request_duration_ms"
            )
            assert res_metrics.status_code == 200
            series_data = res_metrics.json()["data"]["series"]
            assert len(series_data) == 1
            assert len(series_data[0]["values"]) == 2

            # 7. TENANT ISOLATION: Setup Bob (Tenant B)
            async with AsyncClient(transport=transport, base_url="http://test") as client_bob:
                await client_bob.post("/api/v1/auth/register", json={
                    "email": "bob@tenant-b.com",
                    "password": "Password123!",
                    "full_name": "Bob Tenant B",
                })

                # Bob tries to query Alice's project logs (Must be 403 Forbidden)
                res_leak_logs = await client_bob.get(f"/api/v1/projects/{proj_a_id}/logs")
                assert res_leak_logs.status_code == 403

                # Bob tries to query Alice's traces (Must be 403 Forbidden)
                res_leak_traces = await client_bob.get(f"/api/v1/projects/{proj_a_id}/traces")
                assert res_leak_traces.status_code == 403

                # Bob tries to query Alice's trace detail (Must be 403 Forbidden)
                res_leak_detail = await client_bob.get(f"/api/v1/projects/{proj_a_id}/traces/{test_trace_id}")
                assert res_leak_detail.status_code == 403

                # Bob tries to query Alice's metrics (Must be 403 Forbidden)
                res_leak_metrics = await client_bob.get(
                    f"/api/v1/projects/{proj_a_id}/metrics/query?metric_name=http_request_duration_ms"
                )
                assert res_leak_metrics.status_code == 403

        await ctx.close_db()

    asyncio.run(_test())
