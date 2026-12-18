"""Pydantic schemas for Step 2: AI Lead Qualification."""

from __future__ import annotations

import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

_ISO_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


class QualificationLevel(str, Enum):
    """Standardized qualitative level for intent, urgency, and decision-maker likelihood."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class BudgetStatus(str, Enum):
    """Explicit budget commitment state, kept separate from numeric budget."""

    APPROVED = "APPROVED"
    NOT_APPROVED = "NOT_APPROVED"
    UNKNOWN = "UNKNOWN"
    CONTRADICTORY = "CONTRADICTORY"


class TimelineDetail(BaseModel):
    """Structured timeline extracted from a lead's message."""

    raw_text: str = Field(..., min_length=1, description="Original timeline phrase from the lead.")
    timeframe_category: Literal[
        "immediate",
        "within_days",
        "within_weeks",
        "within_months",
        "this_quarter",
        "this_year",
        "long_term",
        "flexible",
        "unknown",
    ] = Field(
        default="unknown",
        description="Normalized timeframe bucket.",
    )
    target_date: str | None = Field(
        default=None,
        description="Explicit target date or quarter if stated (e.g. '2026-Q3' or 'May 2026').",
    )


class EvidenceItem(BaseModel):
    """Supporting verbatim excerpt from the original lead message."""

    field: str = Field(..., min_length=1, description="Qualification field supported by this quote.")
    quote: str = Field(..., min_length=1, description="Exact excerpt from the original lead message.")
    evidence_type: Literal["explicit", "inferred"] = Field(
        default="explicit",
        description="Whether the claim is explicitly stated or inferred from context.",
    )
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional per-claim confidence score (0.0 to 1.0).",
    )


class QualificationLLMOutput(BaseModel):
    """Structured JSON schema expected from the LLM provider."""

    intent: QualificationLevel = Field(..., description="Inferred buying intent.")
    budget: float | None = Field(default=None, ge=0, description="Explicit numeric budget if stated.")
    budget_status: BudgetStatus | None = Field(
        default=None,
        description="Explicit budget state (APPROVED, NOT_APPROVED, UNKNOWN, CONTRADICTORY).",
    )
    currency: str | None = Field(
        default=None,
        description="ISO 4217 3-letter currency code (e.g., USD, EUR, GBP) if budget/currency is stated.",
    )
    timeline: TimelineDetail | None = Field(
        default=None,
        description="Structured timeline if explicitly mentioned; null otherwise.",
    )
    urgency: QualificationLevel = Field(..., description="Inferred urgency level.")
    company_size: int | None = Field(
        default=None,
        ge=1,
        description="Explicit employee/team headcount if stated; null otherwise.",
    )
    industry: str | None = Field(
        default=None,
        description="Industry or vertical if stated or clearly evidenced; null otherwise.",
    )
    requirements: list[str] = Field(
        default_factory=list,
        description="Explicit functional or business requirements mentioned by the lead.",
    )
    decision_maker_likelihood: QualificationLevel = Field(
        ...,
        description="Likelihood the contact is a decision maker.",
    )
    pain_points: list[str] = Field(
        default_factory=list,
        description="Explicit problems or bottlenecks described by the lead.",
    )
    missing_information: list[str] = Field(
        default_factory=list,
        description="Important qualification fields missing from the lead.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence in the extraction (0.0 to 1.0).",
    )
    evidence: list[EvidenceItem] = Field(
        default_factory=list,
        description="Verbatim excerpts from the original lead message supporting extracted claims.",
    )
    contradictions_detected: bool = Field(
        default=False,
        description="True when material unresolved contradictions exist in the lead message.",
    )
    contradiction_reasons: list[str] = Field(
        default_factory=list,
        description="Concise descriptions of detected contradictions.",
    )
    conflicting_evidence: list[EvidenceItem] = Field(
        default_factory=list,
        description="Verbatim excerpts demonstrating conflicting claims.",
    )
    reasoning: str = Field(..., min_length=1, description="Concise explanation of the qualification.")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if not _ISO_CURRENCY_RE.match(cleaned):
            raise ValueError("currency must be a 3-letter ISO 4217 code (e.g., USD, EUR, GBP).")
        return cleaned


class LeadQualificationResult(QualificationLLMOutput):
    """Full qualification result including system-controlled metadata and status."""

    prompt_version: str = Field(..., description="Version identifier of the qualification prompt used.")
    qualification_status: Literal["success", "failed"] = Field(
        ...,
        description="Outcome of the qualification pipeline.",
    )


class LeadQualificationResponse(BaseModel):
    """API response returned by POST /api/v1/leads/{lead_id}/qualify."""

    lead_id: str = Field(..., description="ID of the qualified canonical lead.")
    qualification: LeadQualificationResult = Field(
        ...,
        description="Structured qualification output.",
    )
