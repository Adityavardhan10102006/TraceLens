"""Tests for Phase 06: Evidence Compiler, Secret Redaction, AI Provider Abstraction,
Citation Integrity Validation, Investigation API, RBAC, and Tenant Isolation.
"""

import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient, ASGITransport

from app.ai.providers import DeterministicTestProvider
from app.core.clickhouse import telemetry_client
from app.core.database import get_db
from app.core.errors import DatabaseUnavailableError
from app.main import create_app
from app.services.investigation import validate_investigation_output
from app.services.redaction import SecretRedactor
from tests.conftest_db import DatabaseSessionHelper


def test_secret_redaction_nested_and_multiline():
    """Verify deterministic redaction across API keys, connection strings, cookies, and PEM blocks."""
    redactor = SecretRedactor()
    sample_bundle = {
        "evidence_id": "LOG-001",
        "content": {
            "body": "Failed connecting to postgresql://admin:SuperSecretPass99@db.internal:5432/prod with Bearer eyJhbGciOiJIUzI1NiJ9.abc",
            "nested": {
                "api_key": "sk-test-1234567890abcdef1234",
                "ingestion": "tl_live_abcdef1234567890",
                "cookie": "tracelens_session=xyz987sessiontoken",
                "pem": "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA12345\n67890\n-----END RSA PRIVATE KEY-----",
            },
        },
    }

    redacted, report = redactor.redact_bundle(sample_bundle)
    assert redacted["evidence_id"] == "LOG-001"
    assert "SuperSecretPass99" not in redacted["content"]["body"]
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted["content"]["body"]
    assert "sk-test-1234567890abcdef1234" not in json.dumps(redacted)
    assert "tl_live_abcdef1234567890" not in json.dumps(redacted)
    assert "xyz987sessiontoken" not in json.dumps(redacted)
    assert "MIIEowIBAAKCAQEA12345" not in json.dumps(redacted)
    assert report.total_redactions >= 6


def test_citation_integrity_validation():
    """Verify unknown evidence IDs and invalid schemas are rejected rather than silently stripped."""
    valid_eids = {"INC-001", "LOG-001"}
    valid_rbs = set()

    # 1. Fabricated evidence ID must fail
    bad_payload = json.dumps({
        "status": "completed",
        "executive_summary": "Database pool exhausted.",
        "severity_assessment": "critical",
        "hypotheses": [
            {
                "hypothesis_id": "H1",
                "description": "Pool saturation",
                "supporting_evidence_ids": ["LOG-999"],
                "contradicting_evidence_ids": [],
                "confidence": 0.9,
                "uncertainty_explanation": "None",
            }
        ],
        "supporting_evidence_ids": ["LOG-999"],
        "contradicting_evidence_ids": [],
        "impact_assessment": {},
        "recommended_actions": [],
        "evidence_summary": "Summary",
        "limitations": [],
    })
    parsed, err = validate_investigation_output(bad_payload, valid_evidence_ids=valid_eids, valid_runbook_ids=valid_rbs)
    assert parsed is None
    assert err is not None and "LOG-999" in err

    # 2. Valid evidence ID must pass
    good_payload = bad_payload.replace("LOG-999", "LOG-001")
    parsed_ok, err_ok = validate_investigation_output(good_payload, valid_evidence_ids=valid_eids, valid_runbook_ids=valid_rbs)
    assert err_ok is None
    assert parsed_ok is not None
    assert parsed_ok.status == "completed"


def test_investigation_api_end_to_end_and_rbac():
    """Verify evidence compilation, redaction, AI execution, unconfigured error, RBAC, and isolation."""
    async def _test():
        ctx = DatabaseSessionHelper()
        await ctx.init_db()

        async def override_get_db():
            async with ctx.session_factory() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db

        telemetry_client._in_memory_records["telemetry_logs"].clear()
        telemetry_client._in_memory_records["telemetry_spans"].clear()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Setup user, workspace, project, ingestion key, and incident
            await client.post("/api/v1/auth/register", json={
                "email": "lead@tracelens.local",
                "password": "Password123!",
                "full_name": "Lead SRE",
            })
            ws_res = await client.post("/api/v1/workspaces", json={"name": "AI Ops WS"})
            ws_id = ws_res.json()["data"]["id"]

            proj_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/projects",
                json={"name": "Auth API"},
            )
            proj_id = proj_res.json()["data"]["id"]

            key_res = await client.post(
                f"/api/v1/projects/{proj_id}/ingestion-keys",
                json={"name": "Ingest Key"},
            )
            raw_key = key_res.json()["data"]["raw_key"]

            # Ingest log containing an embedded secret to verify redaction before AI transmission
            await client.post(
                "/api/v1/ingest/otlp",
                headers={"X-TraceLens-Key": raw_key},
                json={
                    "logs": [
                        {
                            "severity_text": "ERROR",
                            "severity_number": 17,
                            "body": "Upstream call failed with Bearer secret_token_12345 on auth-api",
                            "service_name": "auth-api",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    ]
                },
            )

            inc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/incidents",
                json={
                    "title": "Auth API 500 Spike",
                    "project_id": proj_id,
                    "severity": "critical",
                },
            )
            inc_id = inc_res.json()["data"]["id"]

            # 2. Unconfigured AI provider (TRACELENS_AI_ENABLED=false by default) -> explicit 'failed' state, never fake result
            fail_res = await client.post(f"/api/v1/incidents/{inc_id}/investigations")
            assert fail_res.status_code == 201
            fail_data = fail_res.json()["data"]
            assert fail_data["status"] == "failed"
            assert "disabled" in (fail_data["error_message"] or "").lower()
            assert fail_data["redaction_summary"]["total_redactions"] >= 1
            inv_id = fail_data["id"]

            # Verify stored evidence manifest is redacted!
            ev_res = await client.get(f"/api/v1/investigations/{inv_id}/evidence")
            assert ev_res.status_code == 200
            assert "secret_token_12345" not in json.dumps(ev_res.json()["data"])

            # 3. Retry with DeterministicTestProvider returning valid cited analysis
            test_provider = DeterministicTestProvider(
                response_fn=lambda req: json.dumps({
                    "status": "completed",
                    "executive_summary": "Upstream authentication failure observed in auth-api logs.",
                    "severity_assessment": "critical",
                    "hypotheses": [
                        {
                            "hypothesis_id": "H1",
                            "description": "Upstream token rejection caused 500 responses.",
                            "supporting_evidence_ids": ["LOG-001"],
                            "contradicting_evidence_ids": [],
                            "confidence": 0.85,
                            "uncertainty_explanation": "Trace spans were not present in window.",
                        }
                    ],
                    "supporting_evidence_ids": ["INC-001", "LOG-001"],
                    "contradicting_evidence_ids": [],
                    "impact_assessment": {
                        "affected_services": ["auth-api"],
                        "observed_symptoms": ["Upstream call failure"],
                        "impact_indicators": ["ERROR log spike"],
                        "time_window": "Last 30m",
                        "known_unknowns": ["Downstream service health"],
                    },
                    "recommended_actions": [
                        {
                            "action": "Verify upstream token issuer health",
                            "priority": "high",
                            "reason": "Error logs indicate upstream bearer rejection",
                            "supporting_evidence_ids": ["LOG-001"],
                            "runbook_id": None,
                            "caveats": "Read-only diagnostic check",
                        }
                    ],
                    "evidence_summary": "1 incident record and 1 error log analyzed.",
                    "limitations": ["No distributed trace spans available."],
                })
            )

            with patch("app.services.investigation.create_ai_provider", return_value=test_provider):
                retry_res = await client.post(f"/api/v1/investigations/{inv_id}/retry")
                assert retry_res.status_code == 200
                retry_data = retry_res.json()["data"]
                assert retry_data["status"] == "completed"
                assert retry_data["retry_count"] == 1
                assert retry_data["structured_result"]["hypotheses"][0]["confidence"] == 0.85
                # Confirm the prompt sent to the provider did NOT contain the raw secret
                assert "secret_token_12345" not in test_provider.recorded_requests[0].user_prompt

            # 4. Viewer RBAC & Cross-Workspace Isolation
            async with AsyncClient(transport=transport, base_url="http://test") as client_viewer:
                await client_viewer.post("/api/v1/auth/register", json={
                    "email": "viewer@aiops.com",
                    "password": "Password123!",
                    "full_name": "Viewer",
                })
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/members",
                    json={"email": "viewer@aiops.com", "role": "viewer"},
                )

                # Viewer CAN read investigation & evidence
                assert (await client_viewer.get(f"/api/v1/investigations/{inv_id}")).status_code == 200
                # Viewer CANNOT start or retry investigation
                assert (await client_viewer.post(f"/api/v1/incidents/{inc_id}/investigations")).status_code == 403
                assert (await client_viewer.post(f"/api/v1/investigations/{inv_id}/retry")).status_code == 403

            async with AsyncClient(transport=transport, base_url="http://test") as client_outsider:
                await client_outsider.post("/api/v1/auth/register", json={
                    "email": "outsider@other.com",
                    "password": "Password123!",
                    "full_name": "Outsider",
                })
                assert (await client_outsider.get(f"/api/v1/investigations/{inv_id}")).status_code == 403
                assert (await client_outsider.get(f"/api/v1/investigations/{inv_id}/evidence")).status_code == 403

        await ctx.close_db()

    asyncio.run(_test())
