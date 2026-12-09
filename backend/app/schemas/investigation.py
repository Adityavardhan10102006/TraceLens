"""Strict Pydantic schemas for AI Investigation output and citation integrity."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_SEVERITIES = ("critical", "high", "warning", "low", "info")
ALLOWED_PRIORITIES = ("critical", "high", "medium", "low")


class HypothesisItem(BaseModel):
    """A candidate root-cause hypothesis grounded in cited evidence."""

    hypothesis_id: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=5)
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    contradicting_evidence_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    uncertainty_explanation: str = Field(default="")


class ImpactAssessment(BaseModel):
    """Evidence-grounded impact summary."""

    affected_services: List[str] = Field(default_factory=list)
    observed_symptoms: List[str] = Field(default_factory=list)
    impact_indicators: List[str] = Field(default_factory=list)
    time_window: str = Field(default="")
    known_unknowns: List[str] = Field(default_factory=list)


class RecommendedAction(BaseModel):
    """Prioritized remediation or diagnostic step."""

    action: str = Field(..., min_length=3)
    priority: str = Field(...)
    reason: str = Field(..., min_length=3)
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    runbook_id: Optional[str] = Field(default=None)
    caveats: str = Field(default="")

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        val = v.lower().strip()
        if val not in ALLOWED_PRIORITIES:
            raise ValueError(f"Invalid priority '{v}'. Allowed: {ALLOWED_PRIORITIES}")
        return val


class InvestigationStructuredResult(BaseModel):
    """Strict structured output expected from the AI Investigation Engine."""

    status: Literal["completed", "insufficient_evidence"]
    executive_summary: str = Field(..., min_length=5)
    severity_assessment: str = Field(...)
    hypotheses: List[HypothesisItem] = Field(default_factory=list)
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    contradicting_evidence_ids: List[str] = Field(default_factory=list)
    impact_assessment: ImpactAssessment = Field(default_factory=ImpactAssessment)
    recommended_actions: List[RecommendedAction] = Field(default_factory=list)
    evidence_summary: str = Field(default="")
    limitations: List[str] = Field(default_factory=list)

    @field_validator("severity_assessment")
    @classmethod
    def validate_severity(cls, v: str) -> str:
        val = v.lower().strip()
        if val not in ALLOWED_SEVERITIES:
            raise ValueError(f"Invalid severity '{v}'. Allowed: {ALLOWED_SEVERITIES}")
        return val


class AIInvestigationResponse(BaseModel):
    """Public API representation of an AI investigation record."""

    id: uuid.UUID
    incident_id: uuid.UUID
    workspace_id: uuid.UUID
    provider: str
    model: str
    status: str
    prompt_version: str
    structured_result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    token_usage: Optional[Dict[str, Any]] = None
    redaction_summary: Optional[Dict[str, Any]] = None
    retry_count: int = 0
    duration_ms: Optional[int] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
