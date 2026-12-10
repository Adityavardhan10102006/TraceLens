"""Tests for Liveness and Readiness Probes."""

from starlette.testclient import TestClient


def test_liveness_probe_healthz(client: TestClient):
    """Verify that /healthz returns 200 OK and expected status."""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers
    assert "X-Response-Time-Ms" in response.headers


def test_readiness_probe_readyz(client: TestClient, monkeypatch, test_settings):
    """Verify that /readyz returns component statuses when PostgreSQL is reachable."""
    async def _healthy_pg(_settings=None):
        return {"status": "healthy", "message": "Connected", "latency_ms": 1.0}

    monkeypatch.setattr("app.api.health.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.health.check_database_health", _healthy_pg)

    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert "components" in body
    assert "configuration" in body["components"]
    assert "postgres" in body["components"]
    assert "clickhouse" in body["components"]
    assert "redis" in body["components"]


def test_api_v1_health(client: TestClient):
    """Verify that /api/v1/health returns wrapped envelope."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert "data" in body
    assert "meta" in body
    assert body["data"]["status"] == "ok"
    assert body["data"]["version"] == "0.1.0"
    assert "request_id" in body["meta"]


def test_root_index(client: TestClient):
    """Verify root index endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "TraceLens Test"
    assert body["status"] == "online"
