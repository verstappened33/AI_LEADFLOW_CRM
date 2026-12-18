"""Scoring runner delegating directly to the production LeadScoringService."""

from __future__ import annotations

from app.schemas.lead import CanonicalLead
from app.schemas.qualification import LeadQualificationResult
from app.schemas.scoring import ICPProfile, ScoringResult
from app.services.scoring import LeadScoringService


def run_scoring_for_lead(
    *,
    lead: CanonicalLead,
    qualification: LeadQualificationResult,
    scoring_service: LeadScoringService,
    icp_profile: ICPProfile | None = None,
) -> ScoringResult:
    """Invoke the production deterministic LeadScoringService without modifying weights."""
    return scoring_service.score(lead, qualification, icp_profile=icp_profile)
