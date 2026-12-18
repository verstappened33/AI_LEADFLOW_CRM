"""Tests for deterministic action recommendation rules (Step 5)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_action_recommendation_service,
    get_lead_repository,
)
from app.main import create_app
from app.repositories.memory import InMemoryLeadRepository
from app.schemas.actions import ActionPriority, ActionStatus, ActionType
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.scoring import LeadClassification, ScoringResult
from app.services.action_recommendation import (
    ACTION_ROUTING_RULE_VERSION,
    ActionRecommendationService,
    InvalidScoreForRoutingError,
)


def _seed_lead_and_score(
    repo: InMemoryLeadRepository,
    *,
    classification: LeadClassification = LeadClassification.HOT,
    score: int = 90,
    buying_readiness: int = 75,
    business_fit: int = 15,
    review_required: bool = False,
    review_reasons: list[str] | None = None,
) -> tuple[CanonicalLead, Any]:
    lead = CanonicalLead(
        lead_id="11111111-1111-4111-8111-111111111111",
        source=LeadSource.WEBSITE,
        name="Alex Rivera",
        email="alex@riverastudio.com",
        company="Rivera Studio",
        message="Looking for automated lead routing.",
        source_metadata={"external_lead_id": "web_act_1"},
        created_at=datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc),
    )
    repo.save(lead)
    scoring = ScoringResult(
        lead_id=lead.lead_id,
        score=score,
        classification=classification,
        buying_readiness_score=buying_readiness,
        business_fit_score=business_fit,
        factor_scores={},
        maximum_factor_scores={},
        factor_explanations={},
        qualification_confidence=0.9 if not review_required else 0.35,
        review_required=review_required,
        review_reasons=review_reasons or [],
        scoring_version="lead-scoring-v1.0.0",
        scored_at=datetime(2026, 12, 16, 12, 1, 0, tzinfo=timezone.utc),
    )
    stored_score = repo.save_score(scoring)
    return lead, stored_score


def _client_for_repo(repo: InMemoryLeadRepository) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_lead_repository] = lambda: repo
    app.dependency_overrides[get_action_recommendation_service] = lambda: ActionRecommendationService(
        repository=repo
    )
    return TestClient(app)


@pytest.mark.parametrize(
    ("classification", "score", "readiness", "fit", "review_required", "expected_type", "expected_priority"),
    [
        (LeadClassification.HOT, 90, 75, 15, False, ActionType.PRIORITY_FOLLOW_UP, ActionPriority.HIGH),
        (LeadClassification.WARM, 65, 55, 10, False, ActionType.NURTURE_FOLLOW_UP, ActionPriority.MEDIUM),
        (LeadClassification.COLD, 30, 20, 10, False, ActionType.LOW_PRIORITY_NURTURE, ActionPriority.LOW),
        (LeadClassification.HOT, 90, 75, 15, True, ActionType.HUMAN_REVIEW, ActionPriority.HIGH),
        (LeadClassification.WARM, 65, 55, 10, True, ActionType.HUMAN_REVIEW, ActionPriority.MEDIUM),
        (LeadClassification.COLD, 30, 20, 10, True, ActionType.HUMAN_REVIEW, ActionPriority.LOW),
    ],
)
def test_deterministic_routing_matrix(
    classification: LeadClassification,
    score: int,
    readiness: int,
    fit: int,
    review_required: bool,
    expected_type: ActionType,
    expected_priority: ActionPriority,
) -> None:
    repo = InMemoryLeadRepository()
    lead, stored_score = _seed_lead_and_score(
        repo,
        classification=classification,
        score=score,
        buying_readiness=readiness,
        business_fit=fit,
        review_required=review_required,
        review_reasons=["Low confidence"] if review_required else [],
    )
    service = ActionRecommendationService(repository=repo)

    res = service.recommend(lead, stored_score, actor_id="dev:tester")

    assert res.idempotent_replay is False
    assert res.action.action_type == expected_type
    assert res.action.priority == expected_priority
    assert res.action.status == ActionStatus.PENDING_APPROVAL
    assert res.action.approval_required is True
    assert res.action.rule_version == ACTION_ROUTING_RULE_VERSION


def test_repeated_recommendation_is_idempotent() -> None:
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _client_for_repo(repo)

    r1 = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action")
    r2 = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action")

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["idempotent_replay"] is False
    assert r2.json()["idempotent_replay"] is True
    assert r1.json()["action"]["id"] == r2.json()["action"]["id"]
    assert len(repo.list_actions_for_lead(lead.lead_id)) == 1


def test_recommend_action_missing_lead_returns_404() -> None:
    repo = InMemoryLeadRepository()
    client = _client_for_repo(repo)

    resp = client.post("/api/v1/leads/00000000-0000-0000-0000-000000000000/recommend-action")
    assert resp.status_code == 404


def test_recommend_action_missing_score_returns_409() -> None:
    repo = InMemoryLeadRepository()
    lead = CanonicalLead(
        lead_id="11111111-1111-4111-8111-111111111112",
        source=LeadSource.WEBSITE,
        name="No Score Lead",
        email="noscore@example.com",
        created_at=datetime.now(timezone.utc),
    )
    repo.save(lead)
    client = _client_for_repo(repo)

    resp = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action")
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "score_not_found"


def test_recommend_action_rejects_mismatched_lead_score() -> None:
    repo = InMemoryLeadRepository()
    lead, stored_score = _seed_lead_and_score(repo)
    other_lead = lead.model_copy(update={"lead_id": "99999999-9999-4999-8999-999999999999"})
    service = ActionRecommendationService(repository=repo)

    with pytest.raises(InvalidScoreForRoutingError):
        service.recommend(other_lead, stored_score)
