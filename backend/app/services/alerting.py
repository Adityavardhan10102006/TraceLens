"""Alert Evaluation Engine, Deterministic Fingerprinting, and Incident State Machine.

Evaluates enabled AlertRules against ClickHouse telemetry, deduplicates firing alerts
via deterministic SHA-256 fingerprints, drives incident lifecycle transitions, and
records immutable chronological IncidentEvents.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, DatabaseUnavailableError, ValidationError
from app.core.locks import AsyncRedisClient, RedisUnavailableError
from app.models.incident import AlertRule, Incident, IncidentEvent
from app.repositories.incident import (
    AlertRuleRepository,
    IncidentEventRepository,
    IncidentRepository,
)
from app.services.query import TelemetryQueryService

logger = logging.getLogger("tracelens.alerting")


def compute_alert_fingerprint(
    *,
    workspace_id: uuid.UUID,
    project_id: Optional[uuid.UUID],
    alert_rule_id: uuid.UUID,
    service_name: Optional[str] = None,
) -> str:
    """Compute a deterministic 64-char SHA-256 fingerprint for an alert rule instance."""
    raw = f"{workspace_id}:{project_id or '*'}:{alert_rule_id}:{service_name or '*'}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def evaluate_condition(observed: float, operator: str, threshold: float) -> bool:
    """Evaluate a numeric threshold comparison."""
    if operator == ">":
        return observed > threshold
    if operator == ">=":
        return observed >= threshold
    if operator == "<":
        return observed < threshold
    if operator == "<=":
        return observed <= threshold
    if operator == "==":
        return observed == threshold
    if operator == "!=":
        return observed != threshold
    raise ValidationError(f"Unsupported condition operator: {operator}")


def aggregate_values(values: List[float], aggregation: str) -> float:
    """Aggregate a non-empty list of metric values using the configured function."""
    if not values:
        raise ValueError("Cannot aggregate empty values list")
    if aggregation == "avg":
        return sum(values) / len(values)
    if aggregation == "sum":
        return sum(values)
    if aggregation == "min":
        return min(values)
    if aggregation == "max":
        return max(values)
    if aggregation == "count":
        return float(len(values))
    raise ValidationError(f"Unsupported aggregation: {aggregation}")


class AlertEvaluationResult:
    """Structured outcome of evaluating a single alert rule."""

    def __init__(
        self,
        *,
        rule_id: uuid.UUID,
        status: str,  # "firing", "ok", "no_data", "error"
        observed_value: Optional[float] = None,
        incident_id: Optional[uuid.UUID] = None,
        created_new_incident: bool = False,
        resolved_incident: bool = False,
        error: Optional[str] = None,
    ) -> None:
        self.rule_id = rule_id
        self.status = status
        self.observed_value = observed_value
        self.incident_id = incident_id
        self.created_new_incident = created_new_incident
        self.resolved_incident = resolved_incident
        self.error = error


class AlertEvaluator:
    """Evaluates alert rules against telemetry and manages incident deduplication."""

    @staticmethod
    async def evaluate_rule(
        db: AsyncSession,
        rule: AlertRule,
        *,
        now: Optional[datetime] = None,
    ) -> AlertEvaluationResult:
        """Evaluate a single AlertRule within its configured time window.

        Handles missing telemetry ('no_data') and ClickHouse unavailability ('error')
        explicitly without creating false healthy evaluations or resolving active incidents.
        """
        eval_time = now or datetime.now(timezone.utc)
        window_start = eval_time - timedelta(seconds=rule.window_seconds)

        if not rule.project_id:
            rule.last_evaluated_at = eval_time
            rule.last_error = "Alert rule has no associated project_id."
            await db.flush()
            return AlertEvaluationResult(
                rule_id=rule.id,
                status="error",
                error=rule.last_error,
            )

        try:
            metrics_resp = await TelemetryQueryService.query_metrics(
                workspace_id=rule.workspace_id,
                project_id=rule.project_id,
                metric_name=rule.metric_target,
                service=rule.service_name,
                aggregation=rule.aggregation,
                start_time=window_start.isoformat(),
                end_time=eval_time.isoformat(),
            )
        except DatabaseUnavailableError as exc:
            # Never treat telemetry store failure as healthy; never auto-resolve active incidents
            rule.last_evaluated_at = eval_time
            rule.last_error = str(exc.message)
            await db.flush()
            logger.warning("Alert rule %s evaluation skipped due to telemetry store failure: %s", rule.id, exc.message)
            return AlertEvaluationResult(
                rule_id=rule.id,
                status="error",
                error=exc.message,
            )
        except Exception as exc:
            rule.last_evaluated_at = eval_time
            rule.last_error = str(exc)
            await db.flush()
            logger.error("Unexpected error evaluating alert rule %s: %s", rule.id, exc)
            return AlertEvaluationResult(
                rule_id=rule.id,
                status="error",
                error=str(exc),
            )

        # Extract numeric data points across matching series
        points: List[float] = []
        for s in metrics_resp.series:
            for pt in s.values:
                points.append(pt.value)

        rule.last_evaluated_at = eval_time
        rule.last_error = None

        if not points:
            # Explicit no_data handling: do not fabricate zero, do not auto-resolve active incidents
            rule.current_state = "no_data"
            await db.flush()
            return AlertEvaluationResult(rule_id=rule.id, status="no_data")

        observed = aggregate_values(points, rule.aggregation)
        is_firing = evaluate_condition(observed, rule.condition_operator, rule.threshold)

        fingerprint = compute_alert_fingerprint(
            workspace_id=rule.workspace_id,
            project_id=rule.project_id,
            alert_rule_id=rule.id,
            service_name=rule.service_name,
        )

        inc_repo = IncidentRepository(db)
        event_repo = IncidentEventRepository(db)
        active_incident = await inc_repo.get_active_by_fingerprint(rule.workspace_id, fingerprint)

        if is_firing:
            rule.current_state = "firing"
            if active_incident:
                # Deduplicate: update event timeline if transitioning or record evaluation
                await event_repo.record_event(
                    incident_id=active_incident.id,
                    workspace_id=rule.workspace_id,
                    event_type="alert_evaluation_update",
                    actor_type="system",
                    payload={
                        "rule_id": str(rule.id),
                        "observed_value": round(observed, 4),
                        "threshold": rule.threshold,
                        "operator": rule.condition_operator,
                    },
                )
                await db.flush()
                return AlertEvaluationResult(
                    rule_id=rule.id,
                    status="firing",
                    observed_value=observed,
                    incident_id=active_incident.id,
                    created_new_incident=False,
                )

            # Create new incident
            title = f"[{rule.severity.upper()}] {rule.name}"
            if rule.service_name:
                title += f" ({rule.service_name})"

            new_incident = await inc_repo.create_in_workspace(
                workspace_id=rule.workspace_id,
                project_id=rule.project_id,
                alert_rule_id=rule.id,
                runbook_id=rule.runbook_id,
                alert_fingerprint=fingerprint,
                title=title,
                description=(
                    f"Alert rule '{rule.name}' triggered: {rule.aggregation}({rule.metric_target}) = "
                    f"{round(observed, 4)} {rule.condition_operator} {rule.threshold} "
                    f"over {rule.window_seconds}s window."
                ),
                severity=rule.severity,
                status="triggered",
            )
            await event_repo.record_event(
                incident_id=new_incident.id,
                workspace_id=rule.workspace_id,
                event_type="incident_triggered",
                actor_type="system",
                payload={
                    "rule_id": str(rule.id),
                    "rule_name": rule.name,
                    "metric_target": rule.metric_target,
                    "observed_value": round(observed, 4),
                    "threshold": rule.threshold,
                    "operator": rule.condition_operator,
                    "fingerprint": fingerprint,
                },
            )
            await db.flush()
            return AlertEvaluationResult(
                rule_id=rule.id,
                status="firing",
                observed_value=observed,
                incident_id=new_incident.id,
                created_new_incident=True,
            )

        # Healthy condition
        rule.current_state = "ok"
        resolved_flag = False
        resolved_inc_id: Optional[uuid.UUID] = None
        if active_incident and active_incident.status in ("triggered", "open"):
            await inc_repo.resolve_incident(
                active_incident.id,
                rule.workspace_id,
                resolution_notes=(
                    f"Auto-resolved by alert evaluator: {rule.aggregation}({rule.metric_target}) = "
                    f"{round(observed, 4)} returned within threshold."
                ),
            )
            await event_repo.record_event(
                incident_id=active_incident.id,
                workspace_id=rule.workspace_id,
                event_type="incident_resolved",
                actor_type="system",
                payload={
                    "rule_id": str(rule.id),
                    "observed_value": round(observed, 4),
                    "threshold": rule.threshold,
                    "auto_resolved": True,
                },
            )
            resolved_flag = True
            resolved_inc_id = active_incident.id

        await db.flush()
        return AlertEvaluationResult(
            rule_id=rule.id,
            status="ok",
            observed_value=observed,
            incident_id=resolved_inc_id,
            resolved_incident=resolved_flag,
        )

    @classmethod
    async def evaluate_due_rules(cls, db: AsyncSession, *, now: Optional[datetime] = None) -> List[AlertEvaluationResult]:
        """Evaluate all enabled alert rules whose evaluation interval has elapsed."""
        eval_time = now or datetime.now(timezone.utc)
        rule_repo = AlertRuleRepository(db)
        enabled_rules = await rule_repo.list_all_enabled()

        settings = get_settings()
        redis_client = AsyncRedisClient(settings.redis_url)
        results: List[AlertEvaluationResult] = []

        for rule in enabled_rules:
            if rule.last_evaluated_at is not None:
                last_eval = rule.last_evaluated_at
                if last_eval.tzinfo is None:
                    last_eval = last_eval.replace(tzinfo=timezone.utc)
                if (eval_time - last_eval).total_seconds() < rule.evaluation_interval_seconds:
                    continue

            lock_key = f"tracelens:lock:alert_rule:{rule.id}"
            lock_token: Optional[str] = None
            try:
                lock_token = await redis_client.acquire_lock(lock_key, ttl_ms=30_000)
                if lock_token is None:
                    logger.debug(
                        "Skipping alert rule %s; distributed lock is held by another worker.",
                        rule.id,
                    )
                    continue
            except RedisUnavailableError as exc:
                if settings.is_production:
                    logger.error(
                        "Redis unavailable during alert evaluation in production; "
                        "skipping evaluation cycle to prevent duplicate incidents: %s",
                        exc,
                    )
                    break
                logger.warning(
                    "Redis unavailable in %s environment (%s); evaluating rule %s without distributed lock.",
                    settings.env,
                    exc,
                    rule.id,
                )

            try:
                res = await cls.evaluate_rule(db, rule, now=eval_time)
                results.append(res)
            finally:
                if lock_token is not None:
                    try:
                        await redis_client.release_lock(lock_key, lock_token)
                    except RedisUnavailableError as exc:
                        logger.warning(
                            "Failed to release Redis lock %s after evaluation: %s",
                            lock_key,
                            exc,
                        )

        await db.commit()
        return results


class IncidentLifecycleService:
    """Enforces valid incident state machine transitions and transactional event recording."""

    ALLOWED_TRANSITIONS = {
        "open": {"acknowledged", "resolved"},
        "triggered": {"acknowledged", "resolved"},
        "acknowledged": {"resolved", "triggered"},
        "resolved": {"triggered"},
    }

    @classmethod
    async def transition_status(
        cls,
        db: AsyncSession,
        *,
        incident: Incident,
        new_status: str,
        actor_id: Optional[uuid.UUID],
        actor_type: str = "user",
        resolution_notes: Optional[str] = None,
    ) -> Incident:
        """Transition an incident to a new status and record an immutable timeline event."""
        current = incident.status
        allowed = cls.ALLOWED_TRANSITIONS.get(current, set())
        if new_status not in allowed:
            raise ConflictError(
                f"Invalid incident status transition from '{current}' to '{new_status}'. "
                f"Allowed transitions: {sorted(allowed)}"
            )

        now = datetime.now(timezone.utc)
        incident.status = new_status
        event_type = f"incident_{new_status}"

        if new_status == "acknowledged":
            incident.acknowledged_at = now
            if actor_id:
                incident.assignee_id = actor_id
        elif new_status == "resolved":
            incident.resolved_at = now
            if resolution_notes is not None:
                incident.resolution_notes = resolution_notes
        elif new_status == "triggered":
            # Reopening a resolved or acknowledged incident
            incident.resolved_at = None
            event_type = "incident_reopened"

        event_repo = IncidentEventRepository(db)
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type=event_type,
            actor_id=actor_id,
            actor_type=actor_type,
            payload={
                "from_status": current,
                "to_status": new_status,
                "resolution_notes": resolution_notes,
            },
        )
        await db.flush()
        return incident
