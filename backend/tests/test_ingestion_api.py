"""Tests for Ingestion Key Management and OTLP Ingestion Pipeline."""

import asyncio
import uuid
import pytest
from httpx import AsyncClient, ASGITransport

from app.core.clickhouse import telemetry_client
from app.core.database import get_db
from app.main import create_app
from tests.conftest_db import DatabaseSessionHelper


def test_ingestion_key_and_telemetry_pipeline():
    """Verify key generation, secret hash storage, telemetry submission, and key revocation."""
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
            # 1. Setup authenticated user, workspace, and project
            await client.post("/api/v1/auth/register", json={
                "email": "telemetry-admin@tracelens.local",
                "password": "Password123!",
                "full_name": "Telemetry Admin",
            })
            res_ws = await client.post("/api/v1/workspaces", json={"name": "Observability WS"})
            ws_id = res_ws.json()["data"]["id"]

            res_proj = await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "Checkout Service"},
            )
            proj_id = res_proj.json()["data"]["id"]

            # 2. Create ingestion key
            res_key = await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Production Collector Key"},
            )
            assert res_key.status_code == 201
            key_data = res_key.json()["data"]
            raw_key = key_data["raw_key"]
            key_id = key_data["id"]
            assert raw_key.startswith("tl_live_")
            assert key_data["key_prefix"].startswith("tl_live_")

            # 3. Ingest telemetry using X-TraceLens-Key header
            telemetry_payload = {
                "logs": [
                    {
                        "severity_text": "ERROR",
                        "severity_number": 17,
                        "body": "Payment gateway timeout connecting to upstream",
                        "service_name": "checkout-api",
                        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
                        "span_id": "00f067aa0ba902b7",
                        "attributes": {"http.status_code": "504", "customer.tier": "gold"},
                    }
                ],
                "spans": [
                    {
                        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
                        "span_id": "00f067aa0ba902b7",
                        "span_name": "POST /checkout/pay",
                        "duration_ns": 450000000,
                        "status_code": "ERROR",
                        "service_name": "checkout-api",
                    }
                ],
                "metrics": [
                    {
                        "metric_name": "http_requests_total",
                        "metric_type": "counter",
                        "unit": "1",
                        "value": 1.0,
                        "service_name": "checkout-api",
                    }
                ]
            }

            # Unauthenticated submission must fail
            res_no_auth = await client.post("/api/v1/ingest/otlp", json=telemetry_payload)
            assert res_no_auth.status_code == 401

            # Invalid key submission must fail
            res_bad_key = await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": "invalid_key_xyz"},
                json=telemetry_payload,
            )
            assert res_bad_key.status_code == 401

            # Authenticated submission succeeds
            res_ingest = await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json=telemetry_payload,
            )
            assert res_ingest.status_code == 202
            ingest_data = res_ingest.json()["data"]
            assert ingest_data["accepted"] is True
            assert ingest_data["logs_count"] == 1
            assert ingest_data["spans_count"] == 1
            assert ingest_data["metrics_count"] == 1

            # Verify ClickHouse client buffer recorded entries
            logs = telemetry_client.get_in_memory_records("telemetry_logs")
            assert len(logs) >= 1
            assert logs[-1]["body"] == "Payment gateway timeout connecting to upstream"

            # 4. Revoke (delete) the ingestion key
            res_del = await client.delete(f"/api/v1/ingestion-keys/{key_id}")
            assert res_del.status_code == 200

            # 5. Subsequent submission with revoked key is rejected
            res_revoked = await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json=telemetry_payload,
            )
            assert res_revoked.status_code == 401

        await ctx.close_db()

    asyncio.run(_test())
