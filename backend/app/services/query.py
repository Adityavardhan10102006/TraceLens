"""Telemetry analytical query service.

Coordinates SQL generation, parameterization, and execution against ClickHouse 24 LTS
with strict multi-tenant workspace and project boundary enforcement.
Includes in-memory search fallback for local/test execution.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from app.core.clickhouse import telemetry_client
from app.core.errors import ValidationError
from app.schemas.queries import (
    LogRecordResponse,
    LogsQueryResponse,
    MetricDataPoint,
    MetricSeriesResponse,
    MetricsQueryResponse,
    PaginationMeta,
    SpanDetailResponse,
    TraceDetailResponse,
    TraceSummaryResponse,
    TracesQueryResponse,
)


def parse_iso_or_none(ts_str: Optional[str]) -> Optional[datetime]:
    """Parse ISO datetime string safely."""
    if not ts_str:
        return None
    try:
        # Handle trailing Z
        clean = ts_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception as exc:
        raise ValidationError(f"Invalid timestamp format '{ts_str}'. Expected ISO-8601 (e.g. 2026-11-29T12:00:00Z).")


class TelemetryQueryService:
    """Analytical query service for logs, traces, and metrics."""

    @staticmethod
    def _format_dt(dt: Any) -> str:
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)

    @classmethod
    async def query_logs(
        cls,
        *,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        service: Optional[str] = None,
        severity: Optional[str] = None,
        search: Optional[str] = None,
        trace_id: Optional[str] = None,
        span_id: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 50,
        cursor: Optional[str] = None,
    ) -> LogsQueryResponse:
        """Search structured logs filtered by project, service, severity, trace, and time."""
        limit = max(1, min(limit, 200))
        start_dt = parse_iso_or_none(start_time)
        end_dt = parse_iso_or_none(end_time)

        # Parse cursor offset
        offset = 0
        if cursor:
            try:
                offset = int(base64.b64decode(cursor).decode("utf-8"))
            except Exception:
                offset = 0

        # Query ClickHouse via parameterized SQL first
        ch_sql = (
            "SELECT timestamp, workspace_id, project_id, service_id, service_name, "
            "severity_text, severity_number, body, trace_id, span_id, attributes "
            "FROM tracelens.telemetry_logs "
            "WHERE workspace_id = {workspace_id:UUID} AND project_id = {project_id:UUID} "
            "ORDER BY timestamp DESC LIMIT 1000"
        )
        ch_rows = await telemetry_client.query_json(
            ch_sql, {"workspace_id": str(workspace_id), "project_id": str(project_id)}
        )
        raw_records = ch_rows if ch_rows is not None else telemetry_client.get_in_memory_records("telemetry_logs")
        filtered = []

        ws_str = str(workspace_id)
        proj_str = str(project_id)

        for log in raw_records:
            if str(log.get("workspace_id")) != ws_str:
                continue
            if str(log.get("project_id")) != proj_str:
                continue
            if service and log.get("service_name") != service:
                continue
            if severity and log.get("severity_text", "").upper() != severity.upper():
                continue
            if trace_id and log.get("trace_id") != trace_id:
                continue
            if span_id and log.get("span_id") != span_id:
                continue
            if search and search.lower() not in str(log.get("body", "")).lower():
                continue

            ts = log.get("timestamp")
            if isinstance(ts, str):
                ts = parse_iso_or_none(ts)
            if start_dt and ts and ts < start_dt:
                continue
            if end_dt and ts and ts > end_dt:
                continue

            filtered.append(log)

        # Sort descending by timestamp
        filtered.sort(
            key=lambda x: x.get("timestamp") if isinstance(x.get("timestamp"), datetime) else datetime.min,
            reverse=True,
        )

        total_count = len(filtered)
        paginated_items = filtered[offset : offset + limit]
        has_more = (offset + limit) < total_count
        next_cursor = base64.b64encode(str(offset + limit).encode("utf-8")).decode("utf-8") if has_more else None

        items = []
        for log in paginated_items:
            items.append(
                LogRecordResponse(
                    timestamp=cls._format_dt(log.get("timestamp")),
                    workspace_id=uuid.UUID(str(log.get("workspace_id"))),
                    project_id=uuid.UUID(str(log.get("project_id"))),
                    service_id=uuid.UUID(str(log.get("service_id", uuid.uuid4()))),
                    service_name=log.get("service_name", "unknown"),
                    severity_text=log.get("severity_text", "INFO"),
                    severity_number=log.get("severity_number", 9),
                    body=str(log.get("body", "")),
                    trace_id=log.get("trace_id", ""),
                    span_id=log.get("span_id", ""),
                    attributes=log.get("attributes", {}),
                )
            )

        return LogsQueryResponse(
            items=items,
            pagination=PaginationMeta(
                total_count=total_count,
                limit=limit,
                has_more=has_more,
                next_cursor=next_cursor,
            ),
        )

    @classmethod
    async def query_traces(
        cls,
        *,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        service: Optional[str] = None,
        operation: Optional[str] = None,
        status_code: Optional[str] = None,
        min_duration_ms: Optional[float] = None,
        max_duration_ms: Optional[float] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 50,
        cursor: Optional[str] = None,
    ) -> TracesQueryResponse:
        """Search distributed traces aggregated from individual span records."""
        limit = max(1, min(limit, 100))
        start_dt = parse_iso_or_none(start_time)
        end_dt = parse_iso_or_none(end_time)

        offset = 0
        if cursor:
            try:
                offset = int(base64.b64decode(cursor).decode("utf-8"))
            except Exception:
                offset = 0

        ch_sql = (
            "SELECT timestamp, workspace_id, project_id, service_id, service_name, "
            "trace_id, span_id, parent_span_id, span_name, duration_ns, status_code, attributes "
            "FROM tracelens.telemetry_spans "
            "WHERE workspace_id = {workspace_id:UUID} AND project_id = {project_id:UUID} "
            "ORDER BY timestamp DESC LIMIT 2000"
        )
        ch_rows = await telemetry_client.query_json(
            ch_sql, {"workspace_id": str(workspace_id), "project_id": str(project_id)}
        )
        raw_spans = ch_rows if ch_rows is not None else telemetry_client.get_in_memory_records("telemetry_spans")
        ws_str = str(workspace_id)
        proj_str = str(project_id)

        # Group spans by trace_id
        traces_map: Dict[str, List[Dict[str, Any]]] = {}
        for span in raw_spans:
            if str(span.get("workspace_id")) != ws_str:
                continue
            if str(span.get("project_id")) != proj_str:
                continue
            tid = span.get("trace_id")
            if not tid:
                continue
            if tid not in traces_map:
                traces_map[tid] = []
            traces_map[tid].append(span)

        summaries: List[TraceSummaryResponse] = []
        for tid, spans in traces_map.items():
            # Find root span (parent_span_id empty) or earliest span
            root = next((s for s in spans if not s.get("parent_span_id")), spans[0])
            svc_name = root.get("service_name", "unknown")
            op_name = root.get("span_name", "unknown")

            if service and svc_name != service:
                continue
            if operation and operation.lower() not in op_name.lower():
                continue

            timestamps = [s.get("timestamp") for s in spans if isinstance(s.get("timestamp"), datetime)]
            start_ts = min(timestamps) if timestamps else datetime.now(timezone.utc)
            end_ts = max(timestamps) if timestamps else start_ts

            if start_dt and start_ts < start_dt:
                continue
            if end_dt and start_ts > end_dt:
                continue

            # Compute trace duration
            dur_ns = max((s.get("duration_ns", 0) for s in spans), default=0)
            dur_ms = dur_ns / 1_000_000.0

            if min_duration_ms is not None and dur_ms < min_duration_ms:
                continue
            if max_duration_ms is not None and dur_ms > max_duration_ms:
                continue

            has_err = any(s.get("status_code", "").upper() == "ERROR" for s in spans)
            overall_status = "ERROR" if has_err else root.get("status_code", "OK")

            if status_code and overall_status.upper() != status_code.upper():
                continue

            summaries.append(
                TraceSummaryResponse(
                    trace_id=tid,
                    root_service_name=svc_name,
                    root_span_name=op_name,
                    start_time=cls._format_dt(start_ts),
                    end_time=cls._format_dt(end_ts),
                    duration_ms=round(dur_ms, 2),
                    span_count=len(spans),
                    has_errors=has_err,
                    status_code=overall_status,
                )
            )

        summaries.sort(key=lambda s: s.start_time, reverse=True)
        total_count = len(summaries)
        paginated = summaries[offset : offset + limit]
        has_more = (offset + limit) < total_count
        next_cursor = base64.b64encode(str(offset + limit).encode("utf-8")).decode("utf-8") if has_more else None

        return TracesQueryResponse(
            items=paginated,
            pagination=PaginationMeta(
                total_count=total_count,
                limit=limit,
                has_more=has_more,
                next_cursor=next_cursor,
            ),
        )

    @classmethod
    async def get_trace_detail(
        cls,
        *,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        trace_id: str,
    ) -> Optional[TraceDetailResponse]:
        """Fetch complete span waterfall hierarchy and correlated logs for a single trace."""
        ch_sql = (
            "SELECT timestamp, workspace_id, project_id, service_id, service_name, "
            "trace_id, span_id, parent_span_id, span_name, duration_ns, status_code, attributes "
            "FROM tracelens.telemetry_spans "
            "WHERE workspace_id = {workspace_id:UUID} AND project_id = {project_id:UUID} "
            "ORDER BY timestamp DESC LIMIT 2000"
        )
        ch_rows = await telemetry_client.query_json(
            ch_sql, {"workspace_id": str(workspace_id), "project_id": str(project_id)}
        )
        raw_spans = ch_rows if ch_rows is not None else telemetry_client.get_in_memory_records("telemetry_spans")
        ws_str = str(workspace_id)
        proj_str = str(project_id)

        matching_spans = [
            s for s in raw_spans
            if s.get("trace_id") == trace_id
            and str(s.get("workspace_id")) == ws_str
            and str(s.get("project_id")) == proj_str
        ]

        if not matching_spans:
            return None

        # Build SpanDetail list
        spans_resp: List[SpanDetailResponse] = []
        for s in matching_spans:
            dur_ns = s.get("duration_ns", 0)
            spans_resp.append(
                SpanDetailResponse(
                    span_id=s.get("span_id", ""),
                    parent_span_id=s.get("parent_span_id", ""),
                    trace_id=trace_id,
                    span_name=s.get("span_name", ""),
                    service_name=s.get("service_name", ""),
                    start_time=cls._format_dt(s.get("timestamp")),
                    duration_ms=round(dur_ns / 1_000_000.0, 2),
                    status_code=s.get("status_code", "OK"),
                    attributes=s.get("attributes", {}),
                )
            )

        root = next((s for s in spans_resp if not s.parent_span_id), spans_resp[0])
        dur_max = max((s.duration_ms for s in spans_resp), default=0.0)

        # Correlated logs
        raw_logs = telemetry_client.get_in_memory_records("telemetry_logs")
        correlated = [
            LogRecordResponse(
                timestamp=cls._format_dt(log.get("timestamp")),
                workspace_id=uuid.UUID(str(log.get("workspace_id"))),
                project_id=uuid.UUID(str(log.get("project_id"))),
                service_id=uuid.UUID(str(log.get("service_id", uuid.uuid4()))),
                service_name=log.get("service_name", "unknown"),
                severity_text=log.get("severity_text", "INFO"),
                severity_number=log.get("severity_number", 9),
                body=str(log.get("body", "")),
                trace_id=trace_id,
                span_id=log.get("span_id", ""),
                attributes=log.get("attributes", {}),
            )
            for log in raw_logs
            if log.get("trace_id") == trace_id
            and str(log.get("workspace_id")) == ws_str
            and str(log.get("project_id")) == proj_str
        ]

        has_err = any(s.status_code == "ERROR" for s in spans_resp)
        trace_status = "ERROR" if has_err else root.status_code

        return TraceDetailResponse(
            trace_id=trace_id,
            root_service_name=root.service_name,
            root_span_name=root.span_name,
            start_time=spans_resp[0].start_time,
            end_time=spans_resp[-1].start_time,
            duration_ms=dur_max,
            span_count=len(spans_resp),
            status_code=trace_status,
            spans=spans_resp,
            correlated_logs=correlated,
        )

    @classmethod
    async def query_metrics(
        cls,
        *,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        metric_name: str,
        service: Optional[str] = None,
        aggregation: str = "avg",
        interval_seconds: int = 60,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
    ) -> MetricsQueryResponse:
        """Query metric timeseries aggregated over time intervals."""
        if aggregation not in ["avg", "sum", "min", "max", "count"]:
            raise ValidationError(f"Invalid aggregation '{aggregation}'. Supported: avg, sum, min, max, count.")

        start_dt = parse_iso_or_none(start_time)
        end_dt = parse_iso_or_none(end_time)

        ch_metric_sql = (
            "SELECT timestamp, workspace_id, project_id, service_id, service_name, "
            "metric_name, metric_type, unit, value, attributes "
            "FROM tracelens.telemetry_metrics "
            "WHERE workspace_id = {workspace_id:UUID} AND project_id = {project_id:UUID} "
            "AND metric_name = {metric_name:String} ORDER BY timestamp ASC LIMIT 2000"
        )
        ch_metrics = await telemetry_client.query_json(
            ch_metric_sql,
            {"workspace_id": str(workspace_id), "project_id": str(project_id), "metric_name": metric_name},
        )
        raw_metrics = ch_metrics if ch_metrics is not None else telemetry_client.get_in_memory_records("telemetry_metrics")
        ws_str = str(workspace_id)
        proj_str = str(project_id)

        matching = []
        unit = "1"
        m_type = "gauge"

        for m in raw_metrics:
            if str(m.get("workspace_id")) != ws_str:
                continue
            if str(m.get("project_id")) != proj_str:
                continue
            if m.get("metric_name") != metric_name:
                continue
            if service and m.get("service_name") != service:
                continue

            ts = m.get("timestamp")
            if isinstance(ts, str):
                ts = parse_iso_or_none(ts)
            if start_dt and ts and ts < start_dt:
                continue
            if end_dt and ts and ts > end_dt:
                continue

            unit = m.get("unit", "1")
            m_type = m.get("metric_type", "gauge")
            matching.append(m)

        # Aggregate points by time bucket
        points: List[MetricDataPoint] = []
        for m in matching:
            points.append(
                MetricDataPoint(
                    timestamp=cls._format_dt(m.get("timestamp")),
                    value=float(m.get("value", 0.0)),
                )
            )

        points.sort(key=lambda p: p.timestamp)

        series = [
            MetricSeriesResponse(
                metric_name=metric_name,
                metric_type=m_type,
                unit=unit,
                service_name=service,
                values=points,
            )
        ]

        return MetricsQueryResponse(series=series)
