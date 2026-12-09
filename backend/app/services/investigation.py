"""Structured AI Investigation Orchestration & Citation Integrity Service."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import AIProviderError, AIProviderRequest, BaseAIProvider
from app.ai.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_investigation_user_prompt
from app.ai.providers import create_ai_provider
from app.core.config import get_settings
from app.models.incident import AIInvestigation, Incident
from app.repositories.incident import IncidentEventRepository
from app.schemas.investigation import InvestigationStructuredResult
from app.services.evidence import EvidenceBundleCompiler
from app.services.redaction import SecretRedactor

logger = logging.getLogger("tracelens.investigation")


def validate_investigation_output(
    raw_text: str,
    *,
    valid_evidence_ids: Set[str],
    valid_runbook_ids: Set[str],
) -> Tuple[Optional[InvestigationStructuredResult], Optional[str]]:
    """Parse JSON and enforce strict schema & citation integrity against the evidence bundle."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        parsed_json = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON output: {exc}"

    try:
        result = InvestigationStructuredResult.model_validate(parsed_json)
    except PydanticValidationError as exc:
        return None, f"Schema validation failed: {exc}"

    # Citation Integrity Checks
    unknown_ids: Set[str] = set()
    for eid in result.supporting_evidence_ids + result.contradicting_evidence_ids:
        if eid not in valid_evidence_ids:
            unknown_ids.add(eid)

    for hyp in result.hypotheses:
        for eid in hyp.supporting_evidence_ids + hyp.contradicting_evidence_ids:
            if eid not in valid_evidence_ids:
                unknown_ids.add(eid)
        if result.status == "completed" and not hyp.supporting_evidence_ids:
            return None, f"Hypothesis '{hyp.hypothesis_id}' has no supporting_evidence_ids."

    for act in result.recommended_actions:
        for eid in act.supporting_evidence_ids:
            if eid not in valid_evidence_ids:
                unknown_ids.add(eid)
        if act.runbook_id and act.runbook_id not in valid_runbook_ids:
            return None, f"Action references unknown or unauthorized runbook_id '{act.runbook_id}'."

    if unknown_ids:
        return None, f"Output cited unknown evidence IDs not in bundle: {sorted(unknown_ids)}"

    if result.status == "completed" and not result.supporting_evidence_ids:
        return None, "Completed investigation must cite at least one valid supporting_evidence_id."

    return result, None


class InvestigationService:
    """Orchestrates evidence compilation, redaction, AI inference, and validation."""

    @classmethod
    async def execute_investigation(
        cls,
        db: AsyncSession,
        *,
        incident: Incident,
        investigation: AIInvestigation,
        actor_id: Optional[uuid.UUID] = None,
        provider_override: Optional[BaseAIProvider] = None,
    ) -> AIInvestigation:
        """Run the full multi-stage investigation pipeline for a persisted AIInvestigation record."""
        start_time = time.monotonic()
        investigation.status = "running"
        await db.flush()

        # Stage A: Compile and Redact Evidence Bundle
        compile_start = time.monotonic()
        raw_bundle = await EvidenceBundleCompiler.compile_for_incident(db, incident=incident)
        redactor = SecretRedactor()
        redacted_bundle, redaction_report = redactor.redact_bundle(raw_bundle)
        compile_ms = int((time.monotonic() - compile_start) * 1000)

        valid_evidence_ids = set(
            redacted_bundle.get("evidence_integrity_metadata", {}).get("valid_evidence_ids", [])
        )
        valid_runbook_ids = {
            item["content"]["runbook_id"]
            for item in redacted_bundle.get("evidence_items", [])
            if item.get("source_type") == "runbook" and isinstance(item.get("content"), dict) and "runbook_id" in item["content"]
        }

        investigation.evidence_manifest = redacted_bundle
        investigation.redaction_summary = redaction_report.to_dict()
        await db.flush()

        # Stage B-E: Provider Setup & Bounded Correction Loop
        try:
            provider = provider_override or create_ai_provider(get_settings())
        except AIProviderError as exc:
            return await cls._mark_failed(
                db,
                incident=incident,
                investigation=investigation,
                actor_id=actor_id,
                error_message=exc.message,
                duration_ms=int((time.monotonic() - start_time) * 1000),
            )

        investigation.provider = provider.config.provider
        investigation.model = provider.config.model

        validation_feedback: Optional[str] = None
        total_tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        provider_latency_ms = 0
        validated_result: Optional[InvestigationStructuredResult] = None
        last_validation_error: Optional[str] = None

        for attempt in range(2):  # Initial attempt + 1 bounded correction attempt
            user_prompt = build_investigation_user_prompt(
                redacted_bundle,
                validation_feedback=validation_feedback,
            )
            req = AIProviderRequest(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=user_prompt,
                max_tokens=provider.config.max_tokens,
                temperature=provider.config.temperature,
            )
            try:
                resp = await provider.generate_structured_json(req)
            except AIProviderError as exc:
                return await cls._mark_failed(
                    db,
                    incident=incident,
                    investigation=investigation,
                    actor_id=actor_id,
                    error_message=f"[{exc.category}] {exc.message}",
                    duration_ms=int((time.monotonic() - start_time) * 1000),
                )

            provider_latency_ms += resp.latency_ms
            for k in total_tokens:
                total_tokens[k] += resp.token_usage.get(k, 0)

            validated_result, last_validation_error = validate_investigation_output(
                resp.raw_text,
                valid_evidence_ids=valid_evidence_ids,
                valid_runbook_ids=valid_runbook_ids,
            )
            if validated_result is not None:
                break
            validation_feedback = last_validation_error
            logger.warning(
                "Investigation %s validation failed on attempt %d: %s",
                investigation.id,
                attempt + 1,
                last_validation_error,
            )

        total_ms = int((time.monotonic() - start_time) * 1000)

        if validated_result is None:
            return await cls._mark_failed(
                db,
                incident=incident,
                investigation=investigation,
                actor_id=actor_id,
                error_message=f"Output validation failed: {last_validation_error}",
                duration_ms=total_ms,
                token_usage=total_tokens,
            )

        # Success (either 'completed' or 'insufficient_evidence')
        investigation.status = validated_result.status
        investigation.structured_result = validated_result.model_dump()
        investigation.error_message = None
        investigation.token_usage = total_tokens
        investigation.duration_ms = total_ms
        investigation.completed_at = datetime.now(timezone.utc)

        event_repo = IncidentEventRepository(db)
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type=f"ai_investigation_{validated_result.status}",
            actor_id=actor_id,
            actor_type="user" if actor_id else "system",
            payload={
                "investigation_id": str(investigation.id),
                "provider": investigation.provider,
                "model": investigation.model,
                "evidence_count": redacted_bundle.get("evidence_count", 0),
                "redactions": redaction_report.total_redactions,
                "duration_ms": total_ms,
                "compile_ms": compile_ms,
                "provider_latency_ms": provider_latency_ms,
            },
        )
        await db.flush()
        logger.info(
            "Investigation %s finished [status=%s, evidence=%d, redactions=%d, duration_ms=%d]",
            investigation.id,
            investigation.status,
            redacted_bundle.get("evidence_count", 0),
            redaction_report.total_redactions,
            total_ms,
        )
        return investigation

    @staticmethod
    async def _mark_failed(
        db: AsyncSession,
        *,
        incident: Incident,
        investigation: AIInvestigation,
        actor_id: Optional[uuid.UUID],
        error_message: str,
        duration_ms: int,
        token_usage: Optional[Dict[str, int]] = None,
    ) -> AIInvestigation:
        investigation.status = "failed"
        investigation.error_message = error_message
        investigation.duration_ms = duration_ms
        if token_usage:
            investigation.token_usage = token_usage
        investigation.completed_at = datetime.now(timezone.utc)

        event_repo = IncidentEventRepository(db)
        await event_repo.record_event(
            incident_id=incident.id,
            workspace_id=incident.workspace_id,
            event_type="ai_investigation_failed",
            actor_id=actor_id,
            actor_type="user" if actor_id else "system",
            payload={
                "investigation_id": str(investigation.id),
                "error": error_message,
                "duration_ms": duration_ms,
            },
        )
        await db.flush()
        return investigation
