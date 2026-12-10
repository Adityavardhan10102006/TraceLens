"""OpenTelemetry Protocol (OTLP) JSON Normalization & Validation Service.

Converts standard OTLP/HTTP JSON payloads (`resourceLogs`, `resourceSpans`,
`resourceMetrics`) into TraceLens's normalized telemetry items while enforcing
strict validation on identifiers, timestamps, and numeric metric values.
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.errors import ValidationError
from app.schemas.telemetry import (
    TelemetryIngestPayload,
    TelemetryLogItem,
    TelemetryMetricItem,
    TelemetrySpanItem,
)

_HEX_32_RE = re.compile(r"^[0-9a-fA-F]{32}$")
_HEX_16_RE = re.compile(r"^[0-9a-fA-F]{16}$")

_SPAN_STATUS_MAP = {
    0: "UNSET",
    1: "OK",
    2: "ERROR",
    "STATUS_CODE_UNSET": "UNSET",
    "STATUS_CODE_OK": "OK",
    "STATUS_CODE_ERROR": "ERROR",
    "UNSET": "UNSET",
    "OK": "OK",
    "ERROR": "ERROR",
}


def is_otlp_json_payload(raw: Any) -> bool:
    """Return True if the JSON object uses standard OTLP top-level keys."""
    if not isinstance(raw, dict):
        return False
    return any(k in raw for k in ("resourceLogs", "resourceSpans", "resourceMetrics"))


def _extract_any_value(val: Any) -> str:
    """Extract a scalar or JSON-serialized string from an OTLP AnyValue dict."""
    if val is None:
        return ""
    if not isinstance(val, dict):
        return str(val)
    if "stringValue" in val:
        return str(val["stringValue"])
    if "intValue" in val:
        return str(val["intValue"])
    if "doubleValue" in val:
        return str(val["doubleValue"])
    if "boolValue" in val:
        return "true" if val["boolValue"] else "false"
    if "bytesValue" in val:
        return str(val["bytesValue"])
    if "arrayValue" in val:
        arr = val.get("arrayValue", {}).get("values", [])
        return json.dumps([_extract_any_value(item) for item in arr])
    if "kvlistValue" in val:
        kvs = val.get("kvlistValue", {}).get("values", [])
        return json.dumps(_parse_attributes(kvs))
    return json.dumps(val)


def _parse_attributes(attr_list: Any) -> Dict[str, str]:
    """Convert OTLP KeyValue list `[{"key": ..., "value": {...}}]` to flat `Dict[str, str]`."""
    if attr_list is None:
        return {}
    if isinstance(attr_list, dict):
        return {str(k): str(v) for k, v in attr_list.items()}
    if not isinstance(attr_list, list):
        raise ValidationError("OTLP attributes must be a list of KeyValue objects.")
    result: Dict[str, str] = {}
    for entry in attr_list:
        if not isinstance(entry, dict) or "key" not in entry:
            raise ValidationError("Malformed OTLP KeyValue attribute entry.")
        result[str(entry["key"])] = _extract_any_value(entry.get("value"))
    return result


def _parse_unix_nano(raw_nano: Any, *, field_name: str, required: bool = False) -> Optional[datetime]:
    """Parse OTLP string/int nanosecond epoch timestamp into UTC datetime."""
    if raw_nano is None or raw_nano == "" or raw_nano == 0 or raw_nano == "0":
        if required:
            raise ValidationError(f"Missing or zero OTLP timestamp field '{field_name}'.")
        return None
    try:
        ns = int(raw_nano)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid OTLP nanosecond timestamp for '{field_name}'.") from exc
    if ns < 0:
        raise ValidationError(f"Negative OTLP timestamp for '{field_name}'.")
    seconds = ns / 1_000_000_000.0
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise ValidationError(f"Out-of-range OTLP timestamp for '{field_name}'.") from exc


def _validate_trace_id(trace_id: Any, *, required: bool) -> str:
    if not trace_id:
        if required:
            raise ValidationError("Missing required OTLP 'traceId'.")
        return ""
    if not isinstance(trace_id, str) or not _HEX_32_RE.match(trace_id):
        raise ValidationError("Invalid OTLP 'traceId': expected 32-character hexadecimal string.")
    return trace_id.lower()


def _validate_span_id(span_id: Any, *, required: bool, field_name: str = "spanId") -> str:
    if not span_id:
        if required:
            raise ValidationError(f"Missing required OTLP '{field_name}'.")
        return ""
    if not isinstance(span_id, str) or not _HEX_16_RE.match(span_id):
        raise ValidationError(
            f"Invalid OTLP '{field_name}': expected 16-character hexadecimal string."
        )
    return span_id.lower()


def _extract_resource_context(resource_obj: Any) -> Tuple[str, Dict[str, str]]:
    if resource_obj is None:
        return "unknown-service", {}
    if not isinstance(resource_obj, dict):
        raise ValidationError("OTLP 'resource' must be an object.")
    attrs = _parse_attributes(resource_obj.get("attributes"))
    service_name = attrs.get("service.name") or "unknown-service"
    return service_name[:100], attrs


def _extract_scope_attrs(scope_obj: Any) -> Dict[str, str]:
    if not isinstance(scope_obj, dict):
        return {}
    scope_attrs = _parse_attributes(scope_obj.get("attributes"))
    if scope_obj.get("name"):
        scope_attrs["otel.scope.name"] = str(scope_obj["name"])
    if scope_obj.get("version"):
        scope_attrs["otel.scope.version"] = str(scope_obj["version"])
    return scope_attrs


def _extract_numeric_value(dp: Dict[str, Any]) -> float:
    if "asDouble" in dp and dp["asDouble"] is not None:
        raw = dp["asDouble"]
    elif "asInt" in dp and dp["asInt"] is not None:
        raw = dp["asInt"]
    else:
        raise ValidationError("OTLP metric dataPoint missing 'asDouble' or 'asInt'.")
    try:
        val = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError("OTLP metric value must be numeric.") from exc
    if not math.isfinite(val):
        raise ValidationError("OTLP metric value must be finite (NaN/Inf rejected).")
    return val


def normalize_otlp_payload(raw: Dict[str, Any]) -> TelemetryIngestPayload:
    """Validate and normalize a standard OTLP JSON payload into `TelemetryIngestPayload`."""
    if not isinstance(raw, dict):
        raise ValidationError("OTLP payload must be a JSON object.")

    logs: List[TelemetryLogItem] = []
    spans: List[TelemetrySpanItem] = []
    metrics: List[TelemetryMetricItem] = []

    # 1. resourceLogs -> TelemetryLogItem
    resource_logs = raw.get("resourceLogs", [])
    if not isinstance(resource_logs, list):
        raise ValidationError("'resourceLogs' must be a list.")
    for rl in resource_logs:
        if not isinstance(rl, dict):
            raise ValidationError("Each entry in 'resourceLogs' must be an object.")
        service_name, res_attrs = _extract_resource_context(rl.get("resource"))
        scope_logs = rl.get("scopeLogs", [])
        if not isinstance(scope_logs, list):
            raise ValidationError("'scopeLogs' must be a list.")
        for sl in scope_logs:
            if not isinstance(sl, dict):
                raise ValidationError("Each entry in 'scopeLogs' must be an object.")
            scope_attrs = _extract_scope_attrs(sl.get("scope"))
            records = sl.get("logRecords", [])
            if not isinstance(records, list):
                raise ValidationError("'logRecords' must be a list.")
            for rec in records:
                if not isinstance(rec, dict):
                    raise ValidationError("Each entry in 'logRecords' must be an object.")
                ts = _parse_unix_nano(
                    rec.get("timeUnixNano") or rec.get("observedTimeUnixNano"),
                    field_name="timeUnixNano",
                )
                sev_num_raw = rec.get("severityNumber", 9)
                try:
                    sev_num = int(sev_num_raw)
                except (TypeError, ValueError) as exc:
                    raise ValidationError("Invalid OTLP 'severityNumber'.") from exc
                sev_text = str(rec.get("severityText") or "INFO").upper()[:20]
                body = _extract_any_value(rec.get("body"))
                trace_id = _validate_trace_id(rec.get("traceId"), required=False)
                span_id = _validate_span_id(rec.get("spanId"), required=False)
                rec_attrs = _parse_attributes(rec.get("attributes"))
                merged_attrs = {**res_attrs, **scope_attrs, **rec_attrs}
                logs.append(
                    TelemetryLogItem(
                        timestamp=ts,
                        severity_text=sev_text,
                        severity_number=sev_num,
                        body=body,
                        trace_id=trace_id,
                        span_id=span_id,
                        service_name=service_name,
                        attributes=merged_attrs,
                    )
                )

    # 2. resourceSpans -> TelemetrySpanItem
    resource_spans = raw.get("resourceSpans", [])
    if not isinstance(resource_spans, list):
        raise ValidationError("'resourceSpans' must be a list.")
    for rs in resource_spans:
        if not isinstance(rs, dict):
            raise ValidationError("Each entry in 'resourceSpans' must be an object.")
        service_name, res_attrs = _extract_resource_context(rs.get("resource"))
        scope_spans = rs.get("scopeSpans", [])
        if not isinstance(scope_spans, list):
            raise ValidationError("'scopeSpans' must be a list.")
        for ss in scope_spans:
            if not isinstance(ss, dict):
                raise ValidationError("Each entry in 'scopeSpans' must be an object.")
            scope_attrs = _extract_scope_attrs(ss.get("scope"))
            raw_spans = ss.get("spans", [])
            if not isinstance(raw_spans, list):
                raise ValidationError("'spans' must be a list.")
            for sp in raw_spans:
                if not isinstance(sp, dict):
                    raise ValidationError("Each entry in 'spans' must be an object.")
                trace_id = _validate_trace_id(sp.get("traceId"), required=True)
                span_id = _validate_span_id(sp.get("spanId"), required=True, field_name="spanId")
                parent_span_id = _validate_span_id(
                    sp.get("parentSpanId"), required=False, field_name="parentSpanId"
                )
                span_name = str(sp.get("name") or "").strip()
                if not span_name:
                    raise ValidationError("OTLP span missing required 'name'.")
                start_raw = sp.get("startTimeUnixNano")
                end_raw = sp.get("endTimeUnixNano")
                start_dt = _parse_unix_nano(start_raw, field_name="startTimeUnixNano", required=True)
                _ = _parse_unix_nano(end_raw, field_name="endTimeUnixNano", required=True)
                duration_ns = int(end_raw) - int(start_raw)
                if duration_ns < 0:
                    raise ValidationError("OTLP span 'endTimeUnixNano' cannot precede 'startTimeUnixNano'.")

                status_obj = sp.get("status") or {}
                if not isinstance(status_obj, dict):
                    raise ValidationError("OTLP span 'status' must be an object.")
                raw_code = status_obj.get("code", 0)
                status_code = _SPAN_STATUS_MAP.get(raw_code, "UNSET")

                sp_attrs = _parse_attributes(sp.get("attributes"))
                if status_obj.get("message"):
                    sp_attrs["otel.status_description"] = str(status_obj["message"])
                merged_attrs = {**res_attrs, **scope_attrs, **sp_attrs}

                spans.append(
                    TelemetrySpanItem(
                        timestamp=start_dt,
                        trace_id=trace_id,
                        span_id=span_id,
                        parent_span_id=parent_span_id,
                        span_name=span_name[:255],
                        duration_ns=duration_ns,
                        status_code=status_code,
                        service_name=service_name,
                        attributes=merged_attrs,
                    )
                )

    # 3. resourceMetrics -> TelemetryMetricItem
    resource_metrics = raw.get("resourceMetrics", [])
    if not isinstance(resource_metrics, list):
        raise ValidationError("'resourceMetrics' must be a list.")
    for rm in resource_metrics:
        if not isinstance(rm, dict):
            raise ValidationError("Each entry in 'resourceMetrics' must be an object.")
        service_name, res_attrs = _extract_resource_context(rm.get("resource"))
        scope_metrics = rm.get("scopeMetrics", [])
        if not isinstance(scope_metrics, list):
            raise ValidationError("'scopeMetrics' must be a list.")
        for sm in scope_metrics:
            if not isinstance(sm, dict):
                raise ValidationError("Each entry in 'scopeMetrics' must be an object.")
            scope_attrs = _extract_scope_attrs(sm.get("scope"))
            raw_metrics = sm.get("metrics", [])
            if not isinstance(raw_metrics, list):
                raise ValidationError("'metrics' must be a list.")
            for m in raw_metrics:
                if not isinstance(m, dict):
                    raise ValidationError("Each entry in 'metrics' must be an object.")
                metric_name = str(m.get("name") or "").strip()
                if not metric_name:
                    raise ValidationError("OTLP metric missing required 'name'.")
                unit = str(m.get("unit") or "1")[:50]

                if "gauge" in m and isinstance(m["gauge"], dict):
                    dps = m["gauge"].get("dataPoints", [])
                    mtype = "gauge"
                elif "sum" in m and isinstance(m["sum"], dict):
                    dps = m["sum"].get("dataPoints", [])
                    mtype = "counter" if m["sum"].get("isMonotonic") else "gauge"
                elif "histogram" in m and isinstance(m["histogram"], dict):
                    dps = m["histogram"].get("dataPoints", [])
                    mtype = "histogram"
                else:
                    raise ValidationError(
                        f"Unsupported OTLP metric type for '{metric_name}'; expected gauge, sum, or histogram."
                    )

                if not isinstance(dps, list):
                    raise ValidationError("OTLP metric 'dataPoints' must be a list.")

                for dp in dps:
                    if not isinstance(dp, dict):
                        raise ValidationError("Each metric dataPoint must be an object.")
                    ts = _parse_unix_nano(
                        dp.get("timeUnixNano") or dp.get("startTimeUnixNano"),
                        field_name="timeUnixNano",
                    )
                    dp_attrs = _parse_attributes(dp.get("attributes"))

                    if mtype == "histogram":
                        count = int(dp.get("count", 0) or 0)
                        total = float(dp.get("sum", 0.0) or 0.0)
                        if not math.isfinite(total):
                            raise ValidationError("OTLP histogram 'sum' must be finite.")
                        val = (total / count) if count > 0 else total
                        dp_attrs["histogram.count"] = str(count)
                        dp_attrs["histogram.sum"] = str(total)
                    else:
                        val = _extract_numeric_value(dp)

                    merged_attrs = {**res_attrs, **scope_attrs, **dp_attrs}
                    metrics.append(
                        TelemetryMetricItem(
                            timestamp=ts,
                            metric_name=metric_name[:255],
                            metric_type=mtype,
                            unit=unit,
                            value=val,
                            service_name=service_name,
                            attributes=merged_attrs,
                        )
                    )

    return TelemetryIngestPayload(logs=logs, spans=spans, metrics=metrics)
