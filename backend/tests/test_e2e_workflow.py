"""End-to-End Integration Workflow Test (Phase 08).

Executes the complete TraceLens lifecycle using real FastAPI routes,
real sample-app telemetry generation, real AlertEvaluator, real EvidenceBundleCompiler,
real SecretRedactor, and DeterministicTestProvider:

Register -> Login -> Create Workspace -> Create Project -> Create Runbook ->
Generate Ingestion Key -> Generate Sample-App Telemetry -> Ingest Telemetry ->
Query Logs/Traces/Metrics -> Create Alert Rule -> Trigger Alert & Incident ->
Start AI Investigation -> Inspect Evidence -> Acknowledge -> Resolve.
"""

import asyncio
import importlib.util
import json
import os
import sys
from unittest.mock import patch

from httpx import AsyncClient, ASGITransport

# Load sample-app/app.py explicitly without colliding with backend/app
SAMPLE_APP_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "sample-app", "app.py"))
_spec = importlib.util.spec_from_file_location("tracelens_sample_app", SAMPLE_APP_FILE)
_sample_app_mod = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
sys.modules["tracelens_sample_app"] = _sample_app_mod
_spec.loader.exec_module(_sample_app_mod)
SampleAppConfig = _sample_app_mod.SampleAppConfig
simulate_distributed_request = _sample_app_mod.simulate_distributed_request

from app.ai.providers import DeterministicTestProvider  # noqa: E402
from app.core.clickhouse import telemetry_client  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.alerting import AlertEvaluator  # noqa: E402
from tests.conftest_db import DatabaseSessionHelper  # noqa: E402


def test_complete_end_to_end_workflow():
    """Verify the complete Phase 08 end-to-end observability & AI investigation lifecycle."""
    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        # Clear telemetry buffers for clean run
        telemetry_client._in_memory_records["telemetry_logs"].clear()
        telemetry_client._in_memory_records["telemetry_spans"].clear()
        telemetry_client._in_memory_records["telemetry_metrics"].clear()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Register
            reg_res = await client.post("/api/v1/auth/register", json={
                "email": "e2e@tracelens.local",
                "password": "E2EPassword123!",
                "full_name": "E2E Operator",
            })
            assert reg_res.status_code == 201

            # 2. Login
            login_res = await client.post("/api/v1/auth/login", json={
                "email": "e2e@tracelens.local",
                "password": "E2EPassword123!",
            })
            assert login_res.status_code == 200

            # 3. Create Workspace
            ws_res = await client.post("/api/v1/workspaces", json={"name": "E2E Production"})
            assert ws_res.status_code == 201
            ws_id = ws_res.json()["data"]["id"]

            # 4. Create Project
            proj_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "E-Commerce Platform", "description": "Sample-app target"},
            )
            assert proj_res.status_code == 201
            proj_id = proj_res.json()["data"]["id"]

            # 5. Create Runbook
            rb_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/runbooks",
                json={
                    "name": "PostgreSQL Pool Exhaustion Runbook",
                    "content_markdown": "## Steps\n1. Check active connections.\n2. Restart pooler.",
                },
            )
            assert rb_res.status_code == 201
            rb_id = rb_res.json()["data"]["id"]

            # 6. Generate Ingestion Key
            key_res = await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Sample App Key"},
            )
            assert key_res.status_code == 201
            raw_key = key_res.json()["data"]["raw_key"]

            # 7. Generate Sample-App Telemetry (db_error failure scenario -> >400ms latency + ERROR logs/spans)
            sample_cfg = SampleAppConfig(
                ingestion_key=raw_key,
                failure_mode="db_error",
                environment="production",
            )
            batch = simulate_distributed_request(sample_cfg)
            assert len(batch["spans"]) == 4
            assert len(batch["logs"]) == 2
            assert len(batch["metrics"]) == 2
            generated_trace_id = batch["spans"][0]["trace_id"]

            # 8. Ingest Telemetry via OTLP Gateway
            ingest_res = await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json=batch,
            )
            assert ingest_res.status_code == 202
            assert ingest_res.json()["data"]["spans_count"] == 4

            # 9. Query Logs
            logs_res = await client.get(f"/api/v1/projects/{proj_id}/logs?severity=ERROR")
            assert logs_res.status_code == 200
            log_items = logs_res.json()["data"]["items"]
            assert len(log_items) >= 1
            assert "connection pool exhausted" in log_items[0]["body"].lower()

            # 10. Query Traces & Trace Detail Waterfall
            traces_res = await client.get(f"/api/v1/projects/{proj_id}/traces")
            assert traces_res.status_code == 200
            assert traces_res.json()["data"]["items"][0]["trace_id"] == generated_trace_id

            detail_res = await client.get(f"/api/v1/projects/{proj_id}/traces/{generated_trace_id}")
            assert detail_res.status_code == 200
            assert len(detail_res.json()["data"]["spans"]) == 4
            assert len(detail_res.json()["data"]["correlated_logs"]) == 2

            # 11. Query Metrics
            metrics_res = await client.get(
                f"/api/v1/projects/{proj_id}/metrics/query?metric_name=http_request_duration_ms"
            )
            assert metrics_res.status_code == 200
            assert len(metrics_res.json()["data"]["series"][0]["values"]) >= 1

            # 12. Create Alert Rule (> 200ms on api-gateway)
            rule_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/alerts",
                json={
                    "name": "API Gateway High Latency",
                    "project_id": proj_id,
                    "metric_target": "http_request_duration_ms",
                    "condition_operator": ">",
                    "threshold": 200.0,
                    "window_seconds": 300,
                    "service_name": "api-gateway",
                    "aggregation": "avg",
                    "severity": "critical",
                    "runbook_id": rb_id,
                },
            )
            assert rule_res.status_code == 201

            # 13. Run Background Worker Evaluator -> Triggers Incident!
            async with ctx.session_factory() as worker_db:
                eval_results = await AlertEvaluator.evaluate_due_rules(worker_db)
            assert len(eval_results) == 1
            assert eval_results[0].status == "firing"
            assert eval_results[0].created_new_incident is True
            incident_id = str(eval_results[0].incident_id)

            # 14. Start AI Investigation (using DeterministicTestProvider explicitly marked as test adapter)
            test_provider = DeterministicTestProvider(
                response_fn=lambda req: json.dumps({
                    "status": "completed",
                    "executive_summary": "PostgreSQL connection pool exhaustion caused high API gateway latency.",
                    "severity_assessment": "critical",
                    "hypotheses": [
                        {
                            "hypothesis_id": "H1",
                            "description": "postgres-db pool timeout propagated 500 errors to order-service and api-gateway.",
                            "supporting_evidence_ids": ["LOG-001", "TRACE-001", "METRIC-001"],
                            "contradicting_evidence_ids": [],
                            "confidence": 0.91,
                            "uncertainty_explanation": "Connection pool metrics not directly instrumented.",
                        }
                    ],
                    "supporting_evidence_ids": ["INC-001", "LOG-001", "TRACE-001", "METRIC-001"],
                    "contradicting_evidence_ids": [],
                    "impact_assessment": {
                        "affected_services": ["api-gateway", "order-service", "postgres-db"],
                        "observed_symptoms": ["HTTP 500 errors", "Elevated latency >450ms"],
                        "impact_indicators": ["ERROR log emitted", "Alert threshold breached"],
                        "time_window": "Last 30m",
                        "known_unknowns": ["Total customer impact"],
                    },
                    "recommended_actions": [
                        {
                            "action": "Follow PostgreSQL Pool Exhaustion Runbook",
                            "priority": "critical",
                            "reason": "DB pool timeout is root cause in correlated trace",
                            "supporting_evidence_ids": ["LOG-001", "RB-001"],
                            "runbook_id": rb_id,
                            "caveats": "Verify active transactions before restarting pooler",
                        }
                    ],
                    "evidence_summary": "Compiled incident, alert rule, runbook, logs, trace, and metrics.",
                    "limitations": ["Evaluated with DeterministicTestProvider in isolated E2E test."],
                })
            )

            with patch("app.services.investigation.create_ai_provider", return_value=test_provider):
                inv_res = await client.post(f"/api/v1/incidents/{incident_id}/investigations")
            assert inv_res.status_code == 201
            inv_data = inv_res.json()["data"]
            assert inv_data["status"] == "completed"
            inv_id = inv_data["id"]

            # 15. Inspect Evidence & Verify Workspace/Project Attribution
            ev_res = await client.get(f"/api/v1/investigations/{inv_id}/evidence")
            assert ev_res.status_code == 200
            ev_bundle = ev_res.json()["data"]
            assert ev_bundle["workspace_id"] == ws_id
            assert ev_bundle["project_id"] == proj_id
            assert "TRACE-001" in ev_bundle["evidence_integrity_metadata"]["valid_evidence_ids"]

            # 16. Acknowledge Incident
            ack_res = await client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
            assert ack_res.status_code == 200
            assert ack_res.json()["data"]["status"] == "acknowledged"

            # 17. Resolve Incident
            res_res = await client.post(
                f"/api/v1/incidents/{incident_id}/resolve",
                json={"resolution_notes": "Pool size increased and verified."},
            )
            assert res_res.status_code == 200
            assert res_res.json()["data"]["status"] == "resolved"
            event_types = [e["event_type"] for e in res_res.json()["data"]["events"]]
            assert "incident_triggered" in event_types
            assert "ai_investigation_completed" in event_types
            assert "incident_acknowledged" in event_types
            assert "incident_resolved" in event_types

        await ctx.close_db()

    asyncio.run(_test())
