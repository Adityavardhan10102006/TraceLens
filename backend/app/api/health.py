"""TraceLens Health & Readiness Probes.

Spec Reference: PRD §8 & trd.md §15
"""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Response, status

from app.core.clickhouse import telemetry_client
from app.core.config import get_settings
from app.core.database import check_database_health
from app.core.locks import check_redis_health
from app.schemas.common import ComponentHealth, HealthResponse, SuccessResponse

router = APIRouter(tags=["Health & Diagnostics"])


@router.get(
    "/healthz",
    summary="Liveness Probe",
    description="Confirms that the FastAPI process is alive and responding.",
    status_code=status.HTTP_200_OK,
)
async def liveness_probe() -> Dict[str, str]:
    """Process liveness probe for Kubernetes and Docker container healthchecks."""
    return {"status": "ok"}


@router.get(
    "/readyz",
    summary="Readiness Probe",
    description="Evaluates operational readiness of application components.",
)
async def readiness_probe(response: Response) -> HealthResponse:
    """Readiness probe executing real connectivity checks for PostgreSQL, ClickHouse, and Redis."""
    settings = get_settings()

    pg_health = await check_database_health(settings)
    ch_ok, ch_latency_ms, ch_msg = await telemetry_client.ping()
    redis_ok, redis_latency_ms, redis_msg = await check_redis_health(settings)

    # In production, all backing stores are mandatory. In dev/test, ClickHouse and Redis
    # may be absent when running isolated unit tests without Docker; report them as degraded
    # rather than falsely claiming healthy.
    non_pg_failure_status = "unhealthy" if settings.is_production else "degraded"

    components: Dict[str, ComponentHealth] = {
        "configuration": ComponentHealth(status="healthy", message="Validated"),
        "postgres": ComponentHealth(
            status=pg_health["status"],
            message=pg_health["message"],
            latency_ms=pg_health.get("latency_ms"),
        ),
        "clickhouse": ComponentHealth(
            status="healthy" if ch_ok else non_pg_failure_status,
            message=ch_msg,
            latency_ms=ch_latency_ms if ch_ok else None,
        ),
        "redis": ComponentHealth(
            status="healthy" if redis_ok else non_pg_failure_status,
            message=redis_msg,
            latency_ms=redis_latency_ms if redis_ok else None,
        ),
    }

    is_ready = all(comp.status != "unhealthy" for comp in components.values())
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        overall_status = "unready"
    else:
        overall_status = "ready"

    return HealthResponse(
        status=overall_status,
        version="0.1.0",
        environment=settings.env,
        components=components,
    )


@router.get(
    "/api/v1/health",
    summary="API Health Status",
    description="Returns detailed API runtime metadata wrapped in standard response envelope.",
    response_model=SuccessResponse[HealthResponse],
)
async def api_health() -> SuccessResponse[HealthResponse]:
    """API health endpoint returning version, environment, and component status in standard envelope."""
    settings = get_settings()
    health_data = HealthResponse(
        status="ok",
        version="0.1.0",
        environment=settings.env,
    )
    return SuccessResponse(data=health_data)
