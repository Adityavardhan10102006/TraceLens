"""Tests for Alert Rules, Evaluation Engine, Deduplication, Incident Lifecycle, Runbooks, and RBAC."""

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
import uuid

from httpx import AsyncClient, ASGITransport

from app.core.clickhouse import telemetry_client
from app.core.database import get_db
from app.core.errors import DatabaseUnavailableError
from app.main import create_app
from app.services.alerting import AlertEvaluator, compute_alert_fingerprint
from tests.conftest_db import DatabaseSessionHelper


def test_alert_evaluation_deduplication_and_recovery():
    """Verify rule creation, firing, deduplication, auto-recovery, re-triggering, and ClickHouse failure safety."""
    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        # Clear in-memory telemetry buffer for deterministic test
        telemetry_client._in_memory_records["telemetry_metrics"].clear()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Setup user, workspace, project, ingestion key
            await client.post("/api/v1/auth/register", json={
                "email": "sre@tracelens.local",
                "password": "Password123!",
                "full_name": "SRE Lead",
            })
            ws_res = await client.post("/api/v1/workspaces", json={"name": "Alerting WS"})
            ws_id = ws_res.json()["data"]["id"]

            proj_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "Checkout"},
            )
            proj_id = proj_res.json()["data"]["id"]

            key_res = await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Metrics Key"},
            )
            raw_key = key_res.json()["data"]["raw_key"]

            # 2. Create Runbook
            rb_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/runbooks",
                json={
                    "name": "High Latency Runbook",
                    "content_markdown": "## Steps\n1. Check DB connections.",
                },
            )
            assert rb_res.status_code == 201
            rb_id = rb_res.json()["data"]["id"]

            # 3. Reject invalid operator
            bad_rule = await client.post(
                f"/api/v1/workspaces/{ws_id}/alerts",
                json={
                    "name": "Bad Operator Rule",
                    "project_id": proj_id,
                    "metric_target": "latency_ms",
                    "condition_operator": "LIKE",
                    "threshold": 100,
                },
            )
            assert bad_rule.status_code == 422

            # 4. Create valid Alert Rule linked to Runbook
            rule_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/alerts",
                json={
                    "name": "Checkout Latency High",
                    "project_id": proj_id,
                    "metric_target": "checkout_latency_ms",
                    "condition_operator": ">",
                    "threshold": 500.0,
                    "window_seconds": 300,
                    "service_name": "checkout-api",
                    "aggregation": "avg",
                    "severity": "critical",
                    "runbook_id": rb_id,
                },
            )
            assert rule_res.status_code == 201
            rule_id = rule_res.json()["data"]["id"]

            # 5. Evaluate with NO DATA -> must return 'no_data', not fire or fabricate 0
            eval_nodata = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
            assert eval_nodata.status_code == 200
            assert eval_nodata.json()["data"]["status"] == "no_data"
            assert eval_nodata.json()["data"]["incident_id"] is None

            # 6. Ingest firing metric (850ms > 500ms)
            now = datetime.now(timezone.utc)
            await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json={
                    "metrics": [
                        {
                            "metric_name": "checkout_latency_ms",
                            "metric_type": "gauge",
                            "unit": "ms",
                            "value": 850.0,
                            "service_name": "checkout-api",
                            "timestamp": (now - timedelta(seconds=10)).isoformat(),
                        }
                    ]
                },
            )

            # 7. First firing evaluation -> creates new incident
            eval_1 = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
            assert eval_1.status_code == 200
            d1 = eval_1.json()["data"]
            assert d1["status"] == "firing"
            assert d1["created_new_incident"] is True
            inc_id_1 = d1["incident_id"]
            assert inc_id_1 is not None

            # 8. Second firing evaluation -> deduplicates (does NOT create a second incident)
            eval_2 = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
            assert eval_2.status_code == 200
            d2 = eval_2.json()["data"]
            assert d2["status"] == "firing"
            assert d2["created_new_incident"] is False
            assert d2["incident_id"] == inc_id_1

            # Verify timeline has triggered + evaluation update events
            ev_res = await client.get(f"/api/v1/incidents/{inc_id_1}/events")
            assert ev_res.status_code == 200
            event_types = [e["event_type"] for e in ev_res.json()["data"]]
            assert "incident_triggered" in event_types
            assert "alert_evaluation_update" in event_types

            # 9. ClickHouse Unavailable during active incident -> MUST NOT resolve incident!
            with patch(
                "app.services.alerting.TelemetryQueryService.query_metrics",
                new=AsyncMock(side_effect=DatabaseUnavailableError("ClickHouse down")),
            ):
                eval_err = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
                assert eval_err.status_code == 200
                assert eval_err.json()["data"]["status"] == "error"

            inc_check = await client.get(f"/api/v1/incidents/{inc_id_1}")
            assert inc_check.json()["data"]["status"] == "triggered"

            # 10. Metric returns to healthy (120ms <= 500ms) -> auto-resolves incident
            telemetry_client._in_memory_records["telemetry_metrics"].clear()
            await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json={
                    "metrics": [
                        {
                            "metric_name": "checkout_latency_ms",
                            "metric_type": "gauge",
                            "unit": "ms",
                            "value": 120.0,
                            "service_name": "checkout-api",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    ]
                },
            )
            eval_ok = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
            assert eval_ok.status_code == 200
            assert eval_ok.json()["data"]["status"] == "ok"
            assert eval_ok.json()["data"]["resolved_incident"] is True

            inc_resolved = await client.get(f"/api/v1/incidents/{inc_id_1}")
            assert inc_resolved.json()["data"]["status"] == "resolved"

            # 11. New firing breach after resolution -> creates a NEW incident
            telemetry_client._in_memory_records["telemetry_metrics"].clear()
            await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json={
                    "metrics": [
                        {
                            "metric_name": "checkout_latency_ms",
                            "metric_type": "gauge",
                            "unit": "ms",
                            "value": 990.0,
                            "service_name": "checkout-api",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    ]
                },
            )
            eval_retrigger = await client.post(f"/api/v1/alerts/{rule_id}/evaluate")
            assert eval_retrigger.status_code == 200
            d_new = eval_retrigger.json()["data"]
            assert d_new["created_new_incident"] is True
            assert d_new["incident_id"] != inc_id_1

        await ctx.close_db()

    asyncio.run(_test())


def test_incident_lifecycle_rbac_and_isolation():
    """Verify incident state transitions, invalid transition rejection, RBAC viewer restrictions, and tenant isolation."""
    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client_owner:
            # 1. Owner registers & creates workspace
            await client_owner.post("/api/v1/auth/register", json={
                "email": "owner@ws1.com",
                "password": "Password123!",
                "full_name": "Owner",
            })
            ws_res = await client_owner.post("/api/v1/workspaces", json={"name": "WS One"})
            ws1_id = ws_res.json()["data"]["id"]

            # 2. Declare incident manually
            inc_res = await client_owner.post(
                f"/api/v1/workspaces/{ws1_id}/incidents",
                json={"title": "Redis OOM", "severity": "critical"},
            )
            assert inc_res.status_code == 201
            inc_id = inc_res.json()["data"]["id"]
            assert inc_res.json()["data"]["status"] == "triggered"

            # 3. Acknowledge -> Resolve -> Reopen
            ack_res = await client_owner.post(f"/api/v1/incidents/{inc_id}/acknowledge")
            assert ack_res.status_code == 200
            assert ack_res.json()["data"]["status"] == "acknowledged"

            # Cannot acknowledge twice
            ack_twice = await client_owner.post(f"/api/v1/incidents/{inc_id}/acknowledge")
            assert ack_twice.status_code == 409

            res_res = await client_owner.post(
                f"/api/v1/incidents/{inc_id}/resolve",
                json={"resolution_notes": "Increased maxmemory to 8GB"},
            )
            assert res_res.status_code == 200
            assert res_res.json()["data"]["status"] == "resolved"
            assert res_res.json()["data"]["resolution_notes"] == "Increased maxmemory to 8GB"

            reopen_res = await client_owner.post(f"/api/v1/incidents/{inc_id}/reopen")
            assert reopen_res.status_code == 200
            assert reopen_res.json()["data"]["status"] == "triggered"

            # 4. Viewer role cannot mutate incidents or create alerts
            async with AsyncClient(transport=transport, base_url="http://test") as client_viewer:
                await client_viewer.post("/api/v1/auth/register", json={
                    "email": "viewer@ws1.com",
                    "password": "Password123!",
                    "full_name": "Viewer",
                })
                await client_owner.post(
                    f"/api/v1/workspaces/{ws1_id}/members",
                    json={"email": "viewer@ws1.com", "role": "viewer"},
                )

                # Viewer CAN read incident
                v_get = await client_viewer.get(f"/api/v1/incidents/{inc_id}")
                assert v_get.status_code == 200

                # Viewer CANNOT acknowledge incident
                v_ack = await client_viewer.post(f"/api/v1/incidents/{inc_id}/acknowledge")
                assert v_ack.status_code == 403

                # Viewer CANNOT create runbook
                v_rb = await client_viewer.post(
                    f"/api/v1/workspaces/{ws1_id}/runbooks",
                    json={"name": "RB", "content_markdown": "text"},
                )
                assert v_rb.status_code == 403

            # 5. Outsider (different workspace) cannot read incident
            async with AsyncClient(transport=transport, base_url="http://test") as client_outsider:
                await client_outsider.post("/api/v1/auth/register", json={
                    "email": "outsider@ws2.com",
                    "password": "Password123!",
                    "full_name": "Outsider",
                })
                leak_inc = await client_outsider.get(f"/api/v1/incidents/{inc_id}")
                assert leak_inc.status_code == 403

                leak_list = await client_outsider.get(f"/api/v1/workspaces/{ws1_id}/incidents")
                assert leak_list.status_code == 403

        await ctx.close_db()

    asyncio.run(_test())
