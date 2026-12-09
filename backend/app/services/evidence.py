"""Evidence Bundle Compiler for TraceLens AI Investigations.

Assembles a bounded, deterministic, authorization-checked evidence bundle for an incident
from PostgreSQL (incident metadata, alert rules, timeline events, runbooks) and
ClickHouse (logs, trace spans, metrics).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DatabaseUnavailableError
from app.models.incident import AlertRule, Incident, Runbook
from app.repositories.incident import IncidentEventRepository, IncidentRepository
from app.services.query import TelemetryQueryService

logger = logging.getLogger("tracelens.evidence")


@dataclass
class EvidenceLimits:
    """Bounded retrieval and payload size configuration."""

    lookback_minutes: int = 30
    lookahead_minutes: int = 10
    max_events: int = 30
    max_logs: int = 50
    max_traces: int = 15
    max_metrics: int = 40
    max_runbook_chars: int = 4000
    max_total_bytes: int = 120_000


class EvidenceBundleCompiler:
    """Compiles bounded, provenance-preserving evidence bundles for an incident."""

    @classmethod
    async def compile_for_incident(
        cls,
        db: AsyncSession,
        *,
        incident: Incident,
        limits: Optional[EvidenceLimits] = None,
    ) -> Dict[str, Any]:
        """Assemble an evidence bundle strictly scoped to the incident's workspace and project."""
        cfg = limits or EvidenceLimits()
        now = datetime.now(timezone.utc)

        inc_created = incident.created_at
        if inc_created.tzinfo is None:
            inc_created = inc_created.replace(tzinfo=timezone.utc)

        window_start = inc_created - timedelta(minutes=cfg.lookback_minutes)
        window_end = min(now, inc_created + timedelta(minutes=cfg.lookahead_minutes))
        if window_end <= window_start:
            window_end = now

        evidence_items: List[Dict[str, Any]] = []
        unavailable_sources: List[str] = []
        truncation_metadata: Dict[str, Any] = {
            "events_truncated": False,
            "logs_truncated": False,
            "traces_truncated": False,
            "metrics_truncated": False,
            "payload_byte_limit_reached": False,
        }

        # 1. Incident Core Record
        evidence_items.append({
            "evidence_id": "INC-001",
            "source_type": "incident",
            "source_reference": str(incident.id),
            "timestamp": inc_created.isoformat(),
            "project_id": str(incident.project_id) if incident.project_id else None,
            "service_name": None,
            "content": {
                "title": incident.title,
                "description": incident.description or "",
                "severity": incident.severity,
                "status": incident.status,
                "alert_fingerprint": incident.alert_fingerprint,
                "resolution_notes": incident.resolution_notes,
            },
            "retrieval_metadata": {"source": "postgresql.incidents"},
        })

        # 2. Alert Rule (if linked)
        alert_rule: Optional[AlertRule] = None
        if incident.alert_rule_id:
            res = await db.execute(
                select(AlertRule).where(
                    AlertRule.id == incident.alert_rule_id,
                    AlertRule.workspace_id == incident.workspace_id,
                )
            )
            alert_rule = res.scalars().first()
            if alert_rule:
                evidence_items.append({
                    "evidence_id": "RULE-001",
                    "source_type": "alert_rule",
                    "source_reference": str(alert_rule.id),
                    "timestamp": alert_rule.updated_at.isoformat() if alert_rule.updated_at else now.isoformat(),
                    "project_id": str(alert_rule.project_id) if alert_rule.project_id else None,
                    "service_name": alert_rule.service_name,
                    "content": {
                        "name": alert_rule.name,
                        "metric_target": alert_rule.metric_target,
                        "condition": f"{alert_rule.aggregation}({alert_rule.metric_target}) {alert_rule.condition_operator} {alert_rule.threshold}",
                        "window_seconds": alert_rule.window_seconds,
                        "severity": alert_rule.severity,
                    },
                    "retrieval_metadata": {"source": "postgresql.alert_rules"},
                })

        # 3. Incident Timeline Events
        event_repo = IncidentEventRepository(db)
        all_events = await event_repo.list_for_incident(
            incident.id,
            incident.workspace_id,
            limit=cfg.max_events + 1,
        )
        if len(all_events) > cfg.max_events:
            truncation_metadata["events_truncated"] = True
            all_events = all_events[: cfg.max_events]

        for idx, ev in enumerate(all_events, start=1):
            evidence_items.append({
                "evidence_id": f"EVT-{idx:03d}",
                "source_type": "incident_event",
                "source_reference": str(ev.id),
                "timestamp": ev.created_at.isoformat(),
                "project_id": str(incident.project_id) if incident.project_id else None,
                "service_name": alert_rule.service_name if alert_rule else None,
                "content": {
                    "event_type": ev.event_type,
                    "actor_type": ev.actor_type,
                    "payload": ev.payload,
                },
                "retrieval_metadata": {"source": "postgresql.incident_events"},
            })

        # 4. Associated Runbook
        runbook_id = incident.runbook_id or (alert_rule.runbook_id if alert_rule else None)
        if runbook_id:
            rb_res = await db.execute(
                select(Runbook).where(
                    Runbook.id == runbook_id,
                    Runbook.workspace_id == incident.workspace_id,
                )
            )
            runbook = rb_res.scalars().first()
            if runbook:
                md_text = runbook.content_markdown
                if len(md_text) > cfg.max_runbook_chars:
                    md_text = md_text[: cfg.max_runbook_chars] + "\n...[truncated]"
                evidence_items.append({
                    "evidence_id": f"RB-001",
                    "source_type": "runbook",
                    "source_reference": str(runbook.id),
                    "timestamp": runbook.updated_at.isoformat(),
                    "project_id": str(incident.project_id) if incident.project_id else None,
                    "service_name": alert_rule.service_name if alert_rule else None,
                    "content": {
                        "runbook_id": str(runbook.id),
                        "name": runbook.name,
                        "content_markdown": md_text,
                    },
                    "retrieval_metadata": {"source": "postgresql.runbooks"},
                })

        # 5. ClickHouse Telemetry (Logs, Traces, Metrics) if project_id is present
        service_filter = alert_rule.service_name if alert_rule else None
        if incident.project_id:
            # 5a. Logs
            try:
                logs_resp = await TelemetryQueryService.query_logs(
                    workspace_id=incident.workspace_id,
                    project_id=incident.project_id,
                    service=service_filter,
                    start_time=window_start.isoformat(),
                    end_time=window_end.isoformat(),
                    limit=cfg.max_logs,
                )
                if logs_resp.pagination.has_more:
                    truncation_metadata["logs_truncated"] = True
                for idx, log in enumerate(logs_resp.items, start=1):
                    evidence_items.append({
                        "evidence_id": f"LOG-{idx:03d}",
                        "source_type": "log",
                        "source_reference": f"log:{log.timestamp}:{log.trace_id or 'none'}",
                        "timestamp": log.timestamp,
                        "project_id": str(log.project_id),
                        "service_name": log.service_name,
                        "content": {
                            "severity": log.severity_text,
                            "body": log.body,
                            "trace_id": log.trace_id,
                            "span_id": log.span_id,
                            "attributes": log.attributes,
                        },
                        "retrieval_metadata": {"source": "clickhouse.telemetry_logs"},
                    })
            except DatabaseUnavailableError:
                unavailable_sources.append("clickhouse_logs")

            # 5b. Traces
            try:
                traces_resp = await TelemetryQueryService.query_traces(
                    workspace_id=incident.workspace_id,
                    project_id=incident.project_id,
                    service=service_filter,
                    start_time=window_start.isoformat(),
                    end_time=window_end.isoformat(),
                    limit=cfg.max_traces,
                )
                if traces_resp.pagination.has_more:
                    truncation_metadata["traces_truncated"] = True
                for idx, tr in enumerate(traces_resp.items, start=1):
                    evidence_items.append({
                        "evidence_id": f"TRACE-{idx:03d}",
                        "source_type": "trace",
                        "source_reference": tr.trace_id,
                        "timestamp": tr.start_time,
                        "project_id": str(incident.project_id),
                        "service_name": tr.root_service_name,
                        "content": {
                            "trace_id": tr.trace_id,
                            "root_span_name": tr.root_span_name,
                            "duration_ms": tr.duration_ms,
                            "span_count": tr.span_count,
                            "has_errors": tr.has_errors,
                            "status_code": tr.status_code,
                        },
                        "retrieval_metadata": {"source": "clickhouse.telemetry_spans"},
                    })
            except DatabaseUnavailableError:
                unavailable_sources.append("clickhouse_traces")

            # 5c. Metrics (if alert_rule specifies metric_target)
            if alert_rule and alert_rule.metric_target:
                try:
                    metrics_resp = await TelemetryQueryService.query_metrics(
                        workspace_id=incident.workspace_id,
                        project_id=incident.project_id,
                        metric_name=alert_rule.metric_target,
                        service=service_filter,
                        aggregation=alert_rule.aggregation,
                        start_time=window_start.isoformat(),
                        end_time=window_end.isoformat(),
                    )
                    pts = []
                    unit = "1"
                    for s in metrics_resp.series:
                        unit = s.unit
                        pts.extend(s.values)
                    if len(pts) > cfg.max_metrics:
                        truncation_metadata["metrics_truncated"] = True
                        pts = pts[-cfg.max_metrics:]
                    if pts:
                        evidence_items.append({
                            "evidence_id": "METRIC-001",
                            "source_type": "metric",
                            "source_reference": alert_rule.metric_target,
                            "timestamp": pts[-1].timestamp,
                            "project_id": str(incident.project_id),
                            "service_name": service_filter,
                            "content": {
                                "metric_name": alert_rule.metric_target,
                                "unit": unit,
                                "sample_count": len(pts),
                                "samples": [{"timestamp": p.timestamp, "value": p.value} for p in pts],
                            },
                            "retrieval_metadata": {"source": "clickhouse.telemetry_metrics"},
                        })
                except DatabaseUnavailableError:
                    unavailable_sources.append("clickhouse_metrics")
        else:
            unavailable_sources.append("telemetry_unscoped_no_project")

        # 6. Enforce total payload byte limit deterministically
        bounded_items: List[Dict[str, Any]] = []
        running_bytes = 0
        for item in evidence_items:
            encoded_len = len(json.dumps(item, default=str).encode("utf-8"))
            if running_bytes + encoded_len > cfg.max_total_bytes and len(bounded_items) >= 1:
                truncation_metadata["payload_byte_limit_reached"] = True
                break
            bounded_items.append(item)
            running_bytes += encoded_len

        evidence_ids = [item["evidence_id"] for item in bounded_items]
        integrity_hash = hashlib.sha256(",".join(evidence_ids).encode("utf-8")).hexdigest()

        return {
            "bundle_id": str(uuid.uuid4()),
            "incident_id": str(incident.id),
            "workspace_id": str(incident.workspace_id),
            "project_id": str(incident.project_id) if incident.project_id else None,
            "generated_at": now.isoformat(),
            "time_window": {
                "start": window_start.isoformat(),
                "end": window_end.isoformat(),
            },
            "evidence_items": bounded_items,
            "evidence_count": len(bounded_items),
            "truncation_metadata": truncation_metadata,
            "unavailable_sources": unavailable_sources,
            "evidence_integrity_metadata": {
                "valid_evidence_ids": evidence_ids,
                "manifest_sha256": integrity_hash,
                "total_bytes": running_bytes,
            },
        }
