"""Pydantic schemas for Step 4: Generic AI Lead Scoring & Classification."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


class LeadClassification(str, Enum):
    """Deterministic lead classification buckets."""

    HOT = "HOT"
    WARM = "WARM"
    COLD = "COLD"


class CompanySizeRange(BaseModel):
    """Inclusive employee headcount range for ICP matching."""

    min_size: int = Field(..., ge=1, description="Minimum company headcount (inclusive).")
    max_size: int | None = Field(
        default=None,
        ge=1,
        description="Maximum company headcount (inclusive), or null for open-ended.",
    )

    @model_validator(mode="after")
    def validate_bounds(self) -> CompanySizeRange:
        if self.max_size is not None and self.max_size < self.min_size:
            raise ValueError("max_size must be greater than or equal to min_size.")
        return self

    def contains(self, size: int) -> bool:
        if size < self.min_size:
            return False
        if self.max_size is not None and size > self.max_size:
            return False
        return True


class ScoringPreferences(BaseModel):
    """Configurable guardrails and threshold preferences for an ICP profile."""

    confidence_threshold: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
        description="Qualification confidence below this threshold triggers human review.",
    )
    hot_threshold: int = Field(default=80, ge=1, le=100)
    warm_threshold: int = Field(default=50, ge=0, le=99)

    @model_validator(mode="after")
    def validate_thresholds(self) -> ScoringPreferences:
        if self.warm_threshold >= self.hot_threshold:
            raise ValueError("warm_threshold must be strictly less than hot_threshold.")
        return self


class ICPProfile(BaseModel):
    """Configurable Ideal Customer Profile (ICP) for business-fit scoring."""

    profile_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        description="Unique identifier for the ICP profile.",
    )
    profile_name: str = Field(..., min_length=1, description="Human-readable ICP profile name.")
    target_industries: list[str] = Field(
        default_factory=list,
        description="Target industries/verticals (case-insensitive matching).",
    )
    company_size_ranges: list[CompanySizeRange] = Field(
        default_factory=list,
        description="Acceptable company headcount ranges.",
    )
    minimum_budget: float | None = Field(
        default=None,
        ge=0,
        description="Minimum acceptable budget in the profile's currency.",
    )
    preferred_budget: float | None = Field(
        default=None,
        ge=0,
        description="Preferred/ideal budget for full budget-fit points.",
    )
    target_geographies: list[str] = Field(
        default_factory=list,
        description="Optional target geographies/regions.",
    )
    target_requirements: list[str] = Field(
        default_factory=list,
        description="Capabilities/solutions the business offers to match against lead requirements.",
    )
    scoring_preferences: ScoringPreferences = Field(
        default_factory=ScoringPreferences,
        description="Configurable confidence and classification thresholds.",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the profile was created.",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the profile was last updated.",
    )

    @field_validator("profile_name")
    @classmethod
    def validate_profile_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("profile_name must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_budgets(self) -> ICPProfile:
        if (
            self.minimum_budget is not None
            and self.preferred_budget is not None
            and self.preferred_budget < self.minimum_budget
        ):
            raise ValueError("preferred_budget must be greater than or equal to minimum_budget.")
        return self


class LeadScoreRequest(BaseModel):
    """Optional request body for POST /api/v1/leads/{lead_id}/score."""

    icp_profile_id: str | None = Field(
        default=None,
        description="ID of a stored ICPProfile to evaluate business fit against.",
    )
    icp_profile: ICPProfile | None = Field(
        default=None,
        description="Optional inline ICPProfile for ad-hoc scoring without pre-storing a profile.",
    )

    @model_validator(mode="after")
    def validate_profile_selection(self) -> LeadScoreRequest:
        if self.icp_profile_id and self.icp_profile is not None:
            raise ValueError("Provide either icp_profile_id or inline icp_profile, not both.")
        return self


class ScoringResult(BaseModel):
    """Deterministic, explainable lead scoring output."""

    lead_id: str = Field(..., description="ID of the scored canonical lead.")
    score: int = Field(..., ge=0, le=100, description="Overall weighted score (0-100).")
    classification: LeadClassification = Field(..., description="HOT (80-100), WARM (50-79), or COLD (0-49).")
    buying_readiness_score: int = Field(
        ...,
        ge=0,
        le=80,
        description="Sum of non-ICP readiness factors (0-80).",
    )
    business_fit_score: int = Field(
        ...,
        ge=0,
        le=20,
        description="Business fit against ICP (0-20; neutral 10 when unconfigured).",
    )
    factor_scores: dict[str, int] = Field(..., description="Awarded points per factor.")
    maximum_factor_scores: dict[str, int] = Field(..., description="Maximum possible points per factor.")
    factor_explanations: dict[str, str] = Field(..., description="Human-readable rationale per factor.")
    qualification_confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Self-reported qualification confidence from Step 2 (kept separate from score).",
    )
    review_required: bool = Field(
        ...,
        description="True when guardrails flag low confidence, contradictions, or unsupported claims.",
    )
    review_reasons: list[str] = Field(
        default_factory=list,
        description="Explicit reasons why human review is required.",
    )
    icp_profile_id: str | None = Field(
        default=None,
        description="ID of the ICP profile used, or null when unconfigured (neutral fit).",
    )
    icp_snapshot: dict[str, Any] | None = Field(
        default=None,
        description="Snapshot of the ICP configuration used for reproducible scoring history.",
    )
    scoring_version: str = Field(..., description="Version of the deterministic scoring ruleset.")
    scored_at: datetime = Field(..., description="UTC timestamp when the score was computed.")

    @model_validator(mode="after")
    def validate_score_components_sum(self) -> ScoringResult:
        if self.score != self.buying_readiness_score + self.business_fit_score:
            raise ValueError(
                "score must equal buying_readiness_score + business_fit_score."
            )
        return self


class StoredScoreRecord(ScoringResult):
    """Persisted scoring record in lead_scores."""

    id: str = Field(..., description="Unique UUID for this score record.")
    created_at: datetime = Field(..., description="UTC timestamp when stored.")


class LeadScoreResponse(BaseModel):
    """API response returned by POST /api/v1/leads/{lead_id}/score."""

    score_id: str = Field(..., description="Persisted score record ID.")
    scoring: ScoringResult = Field(..., description="Complete deterministic scoring result.")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional non-sensitive metadata (e.g., qualification_id, business_fit_mode).",
    )
