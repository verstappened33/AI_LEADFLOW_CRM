"""Pydantic schemas for Step 6 Evaluation Suite datasets, results, and reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import QualificationLevel
from app.schemas.scoring import LeadClassification


class GroundTruthQualification(BaseModel):
    """Independently authored ground-truth qualification attributes."""

    intent: QualificationLevel
    budget: float | None = Field(default=None, ge=0)
    currency: str | None = None
    timeline_category: Literal[
        "immediate",
        "within_weeks",
        "within_months",
        "this_quarter",
        "this_year",
        "flexible",
        "unknown",
    ] = "unknown"
    urgency: QualificationLevel
    company_size: int | None = Field(default=None, ge=1)
    industry: str | None = None
    decision_maker_likelihood: QualificationLevel
    expected_missing_information: list[str] = Field(default_factory=list)


class SyntheticLeadRecord(BaseModel):
    """One synthetic lead entry in eval/datasets/leads_v1.jsonl."""

    lead_id: str = Field(..., min_length=1)
    source: LeadSource
    scenario_category: str = Field(..., min_length=1)
    raw_payload: dict[str, Any]
    canonical_lead: CanonicalLead


class GroundTruthRecord(BaseModel):
    """Independently authored ground-truth label in eval/datasets/ground_truth_v1.jsonl."""

    lead_id: str = Field(..., min_length=1)
    scenario_category: str = Field(..., min_length=1)
    qualification: GroundTruthQualification
    expected_classification: LeadClassification
    expected_review_required: bool
    rationale: str = Field(..., min_length=1)


class LeadEvaluationItem(BaseModel):
    """Per-lead evaluation outcome combining qualification and scoring."""

    lead_id: str
    source: LeadSource
    scenario_category: str
    expected_classification: LeadClassification
    predicted_classification: LeadClassification | None = None
    expected_review_required: bool
    predicted_review_required: bool | None = None
    score: int | None = None
    qualification_confidence: float | None = None
    qualification_succeeded: bool
    evidence_verified: bool
    error_message: str | None = None
    latency_ms: float = 0.0
    predicted_qualification: dict[str, Any] | None = None
    ground_truth_qualification: dict[str, Any]


class FailureCase(BaseModel):
    """Structured failure-analysis entry."""

    lead_id: str
    scenario: str
    expected_result: str
    actual_result: str
    error_category: str
    explanation: str


class EvaluationReport(BaseModel):
    """Complete reproducible evaluation report saved to eval/reports/."""

    run_id: str
    mode: Literal["offline", "live"]
    dataset_version: str
    dataset_sha256: str
    dataset_size: int
    model_id: str
    prompt_version: str
    scoring_version: str
    configuration: dict[str, Any] = Field(default_factory=dict)
    executed_at: datetime
    successful_requests: int
    failed_requests: int
    retry_count: int = 0
    average_latency_ms: float
    median_latency_ms: float
    estimated_cost_usd: float | None = None
    qualification_metrics: dict[str, Any]
    classification_metrics: dict[str, Any]
    review_metrics: dict[str, Any]
    failure_cases: list[FailureCase] = Field(default_factory=list)
    items: list[LeadEvaluationItem] = Field(default_factory=list)
