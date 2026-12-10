"""Telemetry ingestion gateway endpoint.

Authenticates incoming OTLP telemetry batches using X-TraceLens-Key or
Authorization Bearer ingestion keys, validates the payload against project
and workspace boundaries, and inserts records into ClickHouse.
"""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clickhouse import telemetry_client
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, PayloadTooLargeError, ValidationError
from app.core.rate_limit import get_client_ip, ingestion_rate_limiter
from app.core.security import hash_token
from app.models.workspace import IngestionKey
from app.schemas.telemetry import TelemetryIngestPayload
from app.services.otlp import is_otlp_json_payload, normalize_otlp_payload

router = APIRouter(prefix="/ingest", tags=["Telemetry Ingestion"])


async def authenticate_ingestion_key(
    request: Request,
    x_tracelens_key: Optional[str] = Header(None, alias="X-TraceLens-Key"),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> IngestionKey:
    """Validate ingestion key and resolve workspace & project identity."""
    raw_key = x_tracelens_key
    if not raw_key and authorization and authorization.startswith("Bearer "):
        raw_key = authorization[7:].strip()

    if not raw_key:
        raise AuthenticationError("Missing ingestion key. Provide X-TraceLens-Key header or Bearer token.")

    key_hash = hash_token(raw_key)

    res = await db.execute(
        select(IngestionKey).where(
            IngestionKey.key_hash == key_hash,
            IngestionKey.status == "active",
        )
    )
    key = res.scalars().first()
    if not key:
        raise AuthenticationError("Invalid or revoked ingestion key.")

    # Update last_used_at timestamp
    key.last_used_at = datetime.now(timezone.utc)
    await db.commit()

    return key


async def _parse_ingest_payload(request: Request) -> TelemetryIngestPayload:
    """Decode (including optional gzip) and normalize OTLP JSON or legacy TraceLens JSON."""
    settings = get_settings()
    raw_bytes = await request.body()
    content_encoding = request.headers.get("Content-Encoding", "").lower().strip()

    if content_encoding == "gzip":
        try:
            raw_bytes = gzip.decompress(raw_bytes)
        except OSError as exc:
            raise ValidationError("Invalid gzip-compressed ingestion payload.") from exc
        if len(raw_bytes) > settings.ingestion_max_body_bytes:
            raise PayloadTooLargeError(
                f"Decompressed ingestion payload exceeds maximum allowed size of "
                f"{settings.ingestion_max_body_bytes} bytes."
            )
    elif content_encoding and content_encoding != "identity":
        raise ValidationError(f"Unsupported Content-Encoding '{content_encoding}'.")

    if not raw_bytes:
        raise ValidationError("Empty telemetry ingestion payload.")

    try:
        raw_json = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError("Malformed JSON in telemetry ingestion payload.") from exc

    if is_otlp_json_payload(raw_json):
        return normalize_otlp_payload(raw_json)

    try:
        return TelemetryIngestPayload.model_validate(raw_json)
    except PydanticValidationError as exc:
        raise ValidationError(f"Invalid telemetry payload: {exc.errors()[0].get('msg', 'validation failed')}") from exc


async def _process_ingestion(
    request: Request,
    key: IngestionKey,
) -> Dict[str, Any]:
    """Validate, normalize, and persist telemetry batch for the authenticated project."""
    ingestion_rate_limiter.check(f"{key.project_id}:{get_client_ip(request)}")
    payload = await _parse_ingest_payload(request)
    now = datetime.now(timezone.utc)
    ws_id = key.workspace_id
    proj_id = key.project_id

    # 1. Process Logs
    log_records = []
    for log in payload.logs:
        log_records.append({
            "timestamp": log.timestamp or now,
            "ingested_at": now,
            "workspace_id": str(ws_id),
            "project_id": str(proj_id),
            "service_id": str(uuid.uuid4()),
            "service_name": log.service_name or "default-service",
            "severity_text": log.severity_text.upper(),
            "severity_number": log.severity_number,
            "body": log.body,
            "trace_id": log.trace_id or "",
            "span_id": log.span_id or "",
            "attributes": log.attributes,
        })
    inserted_logs = await telemetry_client.insert_logs(log_records)

    # 2. Process Spans
    span_records = []
    for span in payload.spans:
        span_records.append({
            "timestamp": span.timestamp or now,
            "ingested_at": now,
            "workspace_id": str(ws_id),
            "project_id": str(proj_id),
            "service_id": str(uuid.uuid4()),
            "service_name": span.service_name or "default-service",
            "trace_id": span.trace_id,
            "span_id": span.span_id,
            "parent_span_id": span.parent_span_id or "",
            "span_name": span.span_name,
            "duration_ns": span.duration_ns,
            "status_code": span.status_code,
            "attributes": span.attributes,
        })
    inserted_spans = await telemetry_client.insert_spans(span_records)

    # 3. Process Metrics
    metric_records = []
    for metric in payload.metrics:
        metric_records.append({
            "timestamp": metric.timestamp or now,
            "ingested_at": now,
            "workspace_id": str(ws_id),
            "project_id": str(proj_id),
            "service_id": str(uuid.uuid4()),
            "service_name": metric.service_name or "default-service",
            "metric_name": metric.metric_name,
            "metric_type": metric.metric_type,
            "unit": metric.unit,
            "value": metric.value,
            "attributes": metric.attributes,
        })
    inserted_metrics = await telemetry_client.insert_metrics(metric_records)

    return {
        "data": {
            "accepted": True,
            "logs_count": inserted_logs,
            "spans_count": inserted_spans,
            "metrics_count": inserted_metrics,
            "workspace_id": str(ws_id),
            "project_id": str(proj_id),
        },
        "meta": {"request_id": getattr(request.state, "request_id", None)},
    }


@router.post(
    "/otlp",
    response_model=Dict[str, Any],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest telemetry batch (OTLP JSON or normalized TraceLens JSON)",
)
async def ingest_telemetry(
    request: Request,
    key: IngestionKey = Depends(authenticate_ingestion_key),
) -> Dict[str, Any]:
    """Ingest structured logs, trace spans, and metric points attributed to the authenticated project."""
    return await _process_ingestion(request, key)


@router.post(
    "/v1/traces",
    response_model=Dict[str, Any],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Standard OTLP/HTTP traces endpoint",
)
async def ingest_otlp_traces(
    request: Request,
    key: IngestionKey = Depends(authenticate_ingestion_key),
) -> Dict[str, Any]:
    return await _process_ingestion(request, key)


@router.post(
    "/v1/metrics",
    response_model=Dict[str, Any],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Standard OTLP/HTTP metrics endpoint",
)
async def ingest_otlp_metrics(
    request: Request,
    key: IngestionKey = Depends(authenticate_ingestion_key),
) -> Dict[str, Any]:
    return await _process_ingestion(request, key)


@router.post(
    "/v1/logs",
    response_model=Dict[str, Any],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Standard OTLP/HTTP logs endpoint",
)
async def ingest_otlp_logs(
    request: Request,
    key: IngestionKey = Depends(authenticate_ingestion_key),
) -> Dict[str, Any]:
    return await _process_ingestion(request, key)
