"""Backend API tests for Step 7 CRM Dashboard read-only endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.dependencies import get_lead_repository
from app.main import create_app
from app.repositories.memory import InMemoryLeadRepository
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.scoring import LeadClassification, ScoringResult
from app.services.action_recommendation import ActionRecommendationService


def _seed_dashboard_repo() -> InMemoryLeadRepository:
    repo = InMemoryLeadRepository()
    l1 = CanonicalLead(
        lead_id="11111111-1111-4111-8111-111111111101",
        source=LeadSource.WEBSITE,
        name="Priya Nair",
        email="priya@northstar.example",
        company="Northstar Health",
        message="Looking for automated lead routing.",
        created_at=datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc),
    )
    l2 = CanonicalLead(
        lead_id="11111111-1111-4111-8111-111111111102",
        source=LeadSource.INSTAGRAM,
        name="Sam Patel",
        email="sam@agency.example",
        company="Pulse Agency",
        message="Just browsing.",
        created_at=datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc),
    )
    repo.save(l1)
    repo.save(l2)
    s1 = repo.save_score(
        ScoringResult(
            lead_id=l1.lead_id,
            score=90,
            classification=LeadClassification.HOT,
            buying_readiness_score=75,
            business_fit_score=15,
            factor_scores={},
            maximum_factor_scores={},
            factor_explanations={},
            qualification_confidence=0.92,
            review_required=False,
            review_reasons=[],
            scoring_version="lead-scoring-v1.0.0",
            scored_at=datetime(2026, 12, 15, 10, 5, 0, tzinfo=timezone.utc),
        )
    )
    repo.save_score(
        ScoringResult(
            lead_id=l2.lead_id,
            score=20,
            classification=LeadClassification.COLD,
            buying_readiness_score=10,
            business_fit_score=10,
            factor_scores={},
            maximum_factor_scores={},
            factor_explanations={},
            qualification_confidence=0.40,
            review_required=True,
            review_reasons=["Low confidence"],
            scoring_version="lead-scoring-v1.0.0",
            scored_at=datetime(2026, 12, 16, 10, 5, 0, tzinfo=timezone.utc),
        )
    )
    ActionRecommendationService(repo).recommend(l1, s1, actor_id="dev:test")
    return repo


def _client(repo: InMemoryLeadRepository) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_lead_repository] = lambda: repo
    return TestClient(app)


def test_list_leads_search_filter_and_pagination() -> None:
    client = _client(_seed_dashboard_repo())

    r_all = client.get("/api/v1/leads?page=1&page_size=1")
    assert r_all.status_code == 200
    assert r_all.json()["total"] == 2
    assert r_all.json()["total_pages"] == 2
    assert len(r_all.json()["items"]) == 1

    r_hot = client.get("/api/v1/leads?classification=HOT")
    assert r_hot.json()["total"] == 1
    assert r_hot.json()["items"][0]["name"] == "Priya Nair"

    r_search = client.get("/api/v1/leads?q=Pulse")
    assert r_search.json()["total"] == 1
    assert r_search.json()["items"][0]["name"] == "Sam Patel"

    r_rev = client.get("/api/v1/leads?review_required=true")
    assert r_rev.json()["total"] == 1


def test_lead_detail_and_404() -> None:
    client = _client(_seed_dashboard_repo())

    r_ok = client.get("/api/v1/leads/11111111-1111-4111-8111-111111111101")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["lead"]["name"] == "Priya Nair"
    assert len(body["scores"]) == 1
    assert len(body["actions"]) == 1

    r_404 = client.get("/api/v1/leads/00000000-0000-0000-0000-000000000000")
    assert r_404.status_code == 404


def test_dashboard_summary_activity_and_all_actions() -> None:
    client = _client(_seed_dashboard_repo())

    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    kpis = summary.json()["kpis"]
    assert kpis["total_leads"] == 2
    assert kpis["hot_leads"] == 1
    assert kpis["cold_leads"] == 1
    assert kpis["pending_approvals"] == 1
    assert kpis["review_required_leads"] == 1

    activity = client.get("/api/v1/dashboard/activity?limit=10")
    assert activity.status_code == 200
    assert activity.json()["total"] >= 1

    actions = client.get("/api/v1/actions")
    assert actions.status_code == 200
    assert actions.json()["total"] == 1
