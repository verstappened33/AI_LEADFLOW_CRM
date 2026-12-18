"""Comprehensive unit and integration tests for Step 4: Generic Lead Scoring & Classification."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_lead_intake_service,
    get_lead_repository,
    get_lead_scoring_service,
)
from app.main import create_app
from app.repositories.memory import InMemoryLeadRepository
from app.repositories.supabase import SupabaseLeadRepository
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import (
    EvidenceItem,
    LeadQualificationResult,
    QualificationLevel,
    TimelineDetail,
)
from app.schemas.scoring import (
    CompanySizeRange,
    ICPProfile,
    LeadClassification,
)
from app.services.lead_intake import LeadIntakeService
from app.services.normalizer import LeadNormalizer
from app.services.scoring import LeadScoringService, NEUTRAL_BUSINESS_FIT_SCORE, SCORING_VERSION
from tests.test_supabase_repository import FakeSupabaseClient


def _make_lead(**overrides: Any) -> CanonicalLead:
    defaults: dict[str, Any] = {
        "lead_id": "11111111-1111-4111-8111-111111111111",
        "source": LeadSource.WEBSITE,
        "name": "Alex Rivera",
        "email": "alex@riverastudio.com",
        "phone": "+14155550192",
        "company": "Rivera Studio",
        "message": (
            "We are a 50-person SaaS company with a $45,000 USD budget approved "
            "and need automated lead routing immediately because our team is losing inquiries."
        ),
        "source_metadata": {"external_lead_id": "web_score_1"},
        "created_at": datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    return CanonicalLead(**defaults)


def _make_qualification(**overrides: Any) -> LeadQualificationResult:
    defaults: dict[str, Any] = {
        "intent": QualificationLevel.HIGH,
        "budget": 45000.0,
        "currency": "USD",
        "timeline": TimelineDetail(
            raw_text="immediately",
            timeframe_category="immediate",
            target_date=None,
        ),
        "urgency": QualificationLevel.HIGH,
        "company_size": 50,
        "industry": "SaaS",
        "requirements": ["automated lead routing"],
        "decision_maker_likelihood": QualificationLevel.HIGH,
        "pain_points": ["team is losing inquiries"],
        "missing_information": [],
        "confidence": 0.92,
        "evidence": [
            EvidenceItem(field="budget", quote="$45,000 USD budget approved"),
            EvidenceItem(field="timeline", quote="immediately"),
        ],
        "reasoning": "Strong explicit buying signals.",
        "prompt_version": "lead-qualification-v1.0.0",
        "qualification_status": "success",
    }
    defaults.update(overrides)
    return LeadQualificationResult(**defaults)


def _make_saas_icp() -> ICPProfile:
    return ICPProfile(
        profile_id="22222222-2222-4222-8222-222222222222",
        profile_name="Mid-Market SaaS ICP",
        target_industries=["SaaS", "Healthcare"],
        company_size_ranges=[CompanySizeRange(min_size=11, max_size=200)],
        minimum_budget=20000,
        preferred_budget=40000,
        target_requirements=["lead routing", "automation"],
    )


# ---------------------------------------------------------------------------
# Scoring & Semantic Interpretation Cases
# ---------------------------------------------------------------------------


def test_strong_buying_readiness_and_strong_business_fit_hits_100_hot() -> None:
    service = LeadScoringService()
    result = service.score(_make_lead(), _make_qualification(), _make_saas_icp())

    assert result.buying_readiness_score == 80
    assert result.business_fit_score == 20
    assert result.score == 100
    assert result.classification == LeadClassification.HOT
    assert result.review_required is False
    assert result.icp_profile_id == "22222222-2222-4222-8222-222222222222"
    assert result.scoring_version == SCORING_VERSION


def test_strong_buying_readiness_but_poor_business_fit() -> None:
    service = LeadScoringService()
    lead = _make_lead(
        message="We are a 3-person local bakery with $1,000 USD budget needing lead routing immediately."
    )
    qual = _make_qualification(
        industry="Bakery",
        company_size=3,
        budget=1000.0,
        requirements=["website redesign"],
        pain_points=["slow site"],
        evidence=[EvidenceItem(field="budget", quote="$1,000 USD budget")],
    )
    result = service.score(lead, qual, _make_saas_icp())

    assert result.buying_readiness_score == 80
    assert result.business_fit_score == 0
    assert result.score == 80
    assert result.classification == LeadClassification.HOT
    # Clearly separated: readiness is 80/80 while business fit is 0/20
    assert "0/20" in result.factor_explanations["business_fit"]


def test_weak_buying_readiness_but_strong_business_fit() -> None:
    service = LeadScoringService()
    lead = _make_lead(
        message="Doing general research on SaaS lead routing for our 50-person team, not buying."
    )
    qual = _make_qualification(
        intent=QualificationLevel.LOW,
        budget=None,
        currency=None,
        timeline=None,
        urgency=QualificationLevel.LOW,
        decision_maker_likelihood=QualificationLevel.LOW,
        requirements=["lead routing"],
        pain_points=[],
        evidence=[EvidenceItem(field="intent", quote="not buying")],
    )
    icp = ICPProfile(
        profile_name="SaaS Fit Only",
        target_industries=["SaaS"],
        company_size_ranges=[CompanySizeRange(min_size=11, max_size=200)],
        target_requirements=["lead routing"],
    )
    result = service.score(lead, qual, icp)

    assert result.business_fit_score == 20
    assert result.buying_readiness_score < 20
    assert result.classification == LeadClassification.COLD


def test_no_icp_configured_applies_neutral_business_fit() -> None:
    service = LeadScoringService()
    result = service.score(_make_lead(), _make_qualification(), icp_profile=None)

    assert result.business_fit_score == NEUTRAL_BUSINESS_FIT_SCORE
    assert result.icp_profile_id is None
    assert "unconfigured" in result.factor_explanations["business_fit"].lower()


def test_zero_score_boundary_with_poor_fit_and_minimal_lead() -> None:
    service = LeadScoringService()
    lead = _make_lead(name="Unknown", email=None, phone=None, company=None, message="hi")
    qual = _make_qualification(
        intent=QualificationLevel.LOW,
        budget=0.0,
        currency=None,
        timeline=None,
        urgency=QualificationLevel.UNKNOWN,
        company_size=None,
        industry="Unknown",
        requirements=[],
        pain_points=[],
        decision_maker_likelihood=QualificationLevel.UNKNOWN,
        evidence=[],
        confidence=0.85,
    )
    result = service.score(lead, qual, _make_saas_icp())

    assert result.buying_readiness_score == 0
    assert result.business_fit_score == 0
    assert result.score == 0
    assert result.classification == LeadClassification.COLD


def test_missing_budget_unknown_timeline_and_unknown_authority() -> None:
    service = LeadScoringService()
    qual = _make_qualification(
        budget=None,
        currency=None,
        timeline=None,
        urgency=QualificationLevel.UNKNOWN,
        decision_maker_likelihood=QualificationLevel.UNKNOWN,
        evidence=[EvidenceItem(field="requirements", quote="automated lead routing")],
    )
    result = service.score(_make_lead(), qual, icp_profile=None)

    assert result.factor_scores["budget_readiness"] == 0
    assert result.factor_scores["timeline_and_urgency"] == 0
    assert result.factor_scores["decision_authority"] == 0


def test_contradictory_urgency_next_year_caps_urgency_and_triggers_review() -> None:
    service = LeadScoringService()
    lead = _make_lead(message="This is urgent but we will only look at it next year.")
    qual = _make_qualification(
        timeline=TimelineDetail(raw_text="next year", timeframe_category="this_year"),
        urgency=QualificationLevel.HIGH,
        evidence=[EvidenceItem(field="timeline", quote="next year")],
    )
    result = service.score(lead, qual, icp_profile=None)

    # Timeline (3) + capped urgency (1) = 4/15 instead of 8/15
    assert result.factor_scores["timeline_and_urgency"] == 4
    assert result.review_required is True
    assert any("Contradictory urgency/timeline" in r for r in result.review_reasons)


def test_low_confidence_high_score_triggers_review_without_changing_classification() -> None:
    service = LeadScoringService()
    qual = _make_qualification(confidence=0.35)
    result = service.score(_make_lead(), qual, _make_saas_icp())

    assert result.score == 100
    assert result.classification == LeadClassification.HOT
    assert result.qualification_confidence == 0.35
    assert result.review_required is True
    assert any("below threshold" in r for r in result.review_reasons)


def test_unmatched_evidence_triggers_review_guardrail() -> None:
    service = LeadScoringService()
    qual = _make_qualification(
        evidence=[EvidenceItem(field="budget", quote="Completely fabricated quote")]
    )
    result = service.score(_make_lead(), qual, icp_profile=None)

    assert result.review_required is True
    assert any("Unsupported extraction" in r for r in result.review_reasons)


def test_repeated_scoring_is_deterministic() -> None:
    service = LeadScoringService()
    lead = _make_lead()
    qual = _make_qualification()
    icp = _make_saas_icp()
    fixed_ts = datetime(2026, 12, 16, 15, 0, 0, tzinfo=timezone.utc)

    r1 = service.score(lead, qual, icp, scored_at=fixed_ts)
    r2 = service.score(lead, qual, icp, scored_at=fixed_ts)

    assert r1.model_dump() == r2.model_dump()


# ---------------------------------------------------------------------------
# Persistence & API Integration Cases (Mocked Supabase)
# ---------------------------------------------------------------------------


def _build_supabase_test_client(
    fake: FakeSupabaseClient,
) -> tuple[TestClient, SupabaseLeadRepository]:
    # Add Step 4 tables to FakeSupabaseClient
    fake.tables.setdefault("icp_profiles", [])
    fake.tables.setdefault("lead_scores", [])

    repo = SupabaseLeadRepository(client=fake)
    app = create_app()
    app.dependency_overrides[get_lead_repository] = lambda: repo
    app.dependency_overrides[get_lead_intake_service] = lambda: LeadIntakeService(
        repository=repo, normalizer=LeadNormalizer()
    )
    app.dependency_overrides[get_lead_scoring_service] = lambda: LeadScoringService()
    return TestClient(app), repo


def test_score_endpoint_persists_history_and_audit_events_in_supabase() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_supabase_test_client(fake)

    lead = _make_lead()
    repo.save(lead)
    repo.save_qualification(lead.lead_id, _make_qualification(confidence=0.40))
    icp = repo.save_icp_profile(_make_saas_icp())

    # Score twice: once without ICP (neutral fit), once with stored ICP
    r1 = client.post(f"/api/v1/leads/{lead.lead_id}/score")
    r2 = client.post(
        f"/api/v1/leads/{lead.lead_id}/score",
        json={"icp_profile_id": icp.profile_id},
    )

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["scoring"]["business_fit_score"] == 10
    assert r1.json()["metadata"]["business_fit_mode"] == "unconfigured_neutral"
    assert r2.json()["scoring"]["business_fit_score"] == 20
    assert r2.json()["scoring"]["review_required"] is True
    assert r2.json()["metadata"]["business_fit_mode"] == "configured_icp"

    # Both scores preserved in scoring history with ICP snapshot auditability
    scores = repo.list_scores(lead.lead_id)
    assert len(scores) == 2
    assert scores[0].id != scores[1].id
    assert scores[0].icp_snapshot is None
    assert scores[1].icp_snapshot is not None
    assert scores[1].icp_snapshot["profile_name"] == "Mid-Market SaaS ICP"
    assert scores[1].score == scores[1].buying_readiness_score + scores[1].business_fit_score

    # Both lead_scored and human_review_required events recorded
    events = [e.event_type for e in repo.list_events(lead.lead_id)]
    assert events.count("lead_scored") == 2
    assert events.count("human_review_required") == 2


def test_score_endpoint_missing_lead_returns_404() -> None:
    fake = FakeSupabaseClient()
    client, _ = _build_supabase_test_client(fake)

    resp = client.post("/api/v1/leads/00000000-0000-0000-0000-000000000000/score")
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "lead_not_found"


def test_score_endpoint_missing_qualification_returns_409_and_logs_event() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_supabase_test_client(fake)
    lead = _make_lead()
    repo.save(lead)

    resp = client.post(f"/api/v1/leads/{lead.lead_id}/score")
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "qualification_not_found"
    events = [e.event_type for e in repo.list_events(lead.lead_id)]
    assert "lead_scoring_failed" in events


def test_score_endpoint_invalid_icp_profile_id_returns_404() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_supabase_test_client(fake)
    lead = _make_lead()
    repo.save(lead)
    repo.save_qualification(lead.lead_id, _make_qualification())

    resp = client.post(
        f"/api/v1/leads/{lead.lead_id}/score",
        json={"icp_profile_id": "99999999-9999-4999-8999-999999999999"},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "icp_profile_not_found"


def test_in_memory_repository_supports_scores_and_icp_profiles() -> None:
    repo = InMemoryLeadRepository()
    lead = _make_lead()
    repo.save(lead)
    repo.save_qualification(lead.lead_id, _make_qualification())
    icp = repo.save_icp_profile(_make_saas_icp())
    assert repo.get_icp_profile(icp.profile_id) is not None
    assert len(repo.list_icp_profiles()) == 1

    scoring = LeadScoringService().score(lead, _make_qualification(), icp)
    stored = repo.save_score(scoring)
    assert stored.score == 100
    assert len(repo.list_scores(lead.lead_id)) == 1
