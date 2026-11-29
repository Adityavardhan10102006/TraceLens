"""TraceLens Health & Readiness Probes.

Spec Reference: PRD §8 & trd.md §15
"""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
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
    """Readiness probe checking application initialization status."""
    settings = get_settings()

    # In Phase 01 foundation: verify configuration is loaded and valid
    components: Dict[str, ComponentHealth] = {
        "configuration": ComponentHealth(status="healthy", message="Validated"),
        "postgres": ComponentHealth(
            status="healthy",
            message=f"Configured for host '{settings.postgres_host}'",
        ),
        "clickhouse": ComponentHealth(
            status="healthy",
            message=f"Configured for host '{settings.clickhouse_host}'",
        ),
        "redis": ComponentHealth(
            status="healthy",
            message="Configured",
        ),
    }

    # Evaluate overall status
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
