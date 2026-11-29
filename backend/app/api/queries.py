"""Telemetry query API router.

Exposes TRD §7 analytical endpoints:
- GET /projects/{project_id}/logs
- GET /projects/{project_id}/traces
- GET /projects/{project_id}/traces/{trace_id}
- GET /projects/{project_id}/metrics/query
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.ingestion_keys import verify_project_access
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.models.user import User
from app.schemas.queries import (
    LogsQueryResponse,
    MetricsQueryResponse,
    TraceDetailResponse,
    TracesQueryResponse,
)
from app.services.query import TelemetryQueryService

router = APIRouter(prefix="/projects", tags=["Telemetry Queries"])


@router.get(
    "/{project_id}/logs",
    response_model=Dict[str, Any],
    summary="Query and search project logs",
)
async def get_project_logs(
    project_id: uuid.UUID,
    request: Request,
    service: Optional[str] = Query(None, description="Filter by service name"),
    severity: Optional[str] = Query(None, description="Filter by severity level (INFO, WARN, ERROR)"),
    search: Optional[str] = Query(None, description="Text search in log body"),
    trace_id: Optional[str] = Query(None, description="Correlated trace ID"),
    span_id: Optional[str] = Query(None, description="Correlated span ID"),
    start_time: Optional[str] = Query(None, description="ISO-8601 start timestamp"),
    end_time: Optional[str] = Query(None, description="ISO-8601 end timestamp"),
    limit: int = Query(50, ge=1, le=200, description="Page limit"),
    cursor: Optional[str] = Query(None, description="Pagination cursor"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve filtered, paginated logs strictly scoped to the project boundary."""
    project = await verify_project_access(project_id, current_user, db)

    result = await TelemetryQueryService.query_logs(
        workspace_id=project.workspace_id,
        project_id=project.id,
        service=service,
        severity=severity,
        search=search,
        trace_id=trace_id,
        span_id=span_id,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        cursor=cursor,
    )

    return {
        "data": result.model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/{project_id}/traces",
    response_model=Dict[str, Any],
    summary="Search project traces",
)
async def get_project_traces(
    project_id: uuid.UUID,
    request: Request,
    service: Optional[str] = Query(None, description="Root service name"),
    operation: Optional[str] = Query(None, description="Operation or span name"),
    status_code: Optional[str] = Query(None, description="Status code (OK, ERROR)"),
    min_duration_ms: Optional[float] = Query(None, ge=0, description="Minimum duration in ms"),
    max_duration_ms: Optional[float] = Query(None, ge=0, description="Maximum duration in ms"),
    start_time: Optional[str] = Query(None, description="ISO-8601 start timestamp"),
    end_time: Optional[str] = Query(None, description="ISO-8601 end timestamp"),
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    cursor: Optional[str] = Query(None, description="Pagination cursor"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Search and aggregate trace summaries."""
    project = await verify_project_access(project_id, current_user, db)

    result = await TelemetryQueryService.query_traces(
        workspace_id=project.workspace_id,
        project_id=project.id,
        service=service,
        operation=operation,
        status_code=status_code,
        min_duration_ms=min_duration_ms,
        max_duration_ms=max_duration_ms,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        cursor=cursor,
    )

    return {
        "data": result.model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/{project_id}/traces/{trace_id}",
    response_model=Dict[str, Any],
    summary="Get complete trace details and waterfall spans",
)
async def get_project_trace_detail(
    project_id: uuid.UUID,
    trace_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve complete span tree and correlated logs for a single trace."""
    project = await verify_project_access(project_id, current_user, db)

    result = await TelemetryQueryService.get_trace_detail(
        workspace_id=project.workspace_id,
        project_id=project.id,
        trace_id=trace_id,
    )
    if not result:
        raise NotFoundError("Trace", trace_id)

    return {
        "data": result.model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.get(
    "/{project_id}/metrics/query",
    response_model=Dict[str, Any],
    summary="Query metric timeseries",
)
async def get_project_metrics(
    project_id: uuid.UUID,
    request: Request,
    metric_name: str = Query(..., description="Target metric name"),
    service: Optional[str] = Query(None, description="Filter by service"),
    aggregation: str = Query("avg", description="Aggregation function (avg, sum, min, max, count)"),
    interval_seconds: int = Query(60, ge=1, le=86400, description="Bucket interval in seconds"),
    start_time: Optional[str] = Query(None, description="ISO-8601 start timestamp"),
    end_time: Optional[str] = Query(None, description="ISO-8601 end timestamp"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Query time-series metric data points."""
    project = await verify_project_access(project_id, current_user, db)

    result = await TelemetryQueryService.query_metrics(
        workspace_id=project.workspace_id,
        project_id=project.id,
        metric_name=metric_name,
        service=service,
        aggregation=aggregation,
        interval_seconds=interval_seconds,
        start_time=start_time,
        end_time=end_time,
    )

    return {
        "data": result.model_dump(),
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }
