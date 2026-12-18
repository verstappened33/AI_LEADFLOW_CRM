"""Tests for human approval, rejection, state machine, and reviewer identity (Step 5)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_action_approval_service,
    get_action_execution_service,
    get_action_recommendation_service,
    get_lead_repository,
)
from app.main import create_app
from app.repositories.memory import InMemoryLeadRepository
from app.schemas.actions import ActionStatus
from app.services.action_approval import ActionApprovalService
from app.services.action_execution import ActionExecutionService
from app.services.action_recommendation import ActionRecommendationService
from tests.test_action_recommendation import _seed_lead_and_score


def _build_client(repo: InMemoryLeadRepository) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_lead_repository] = lambda: repo
    app.dependency_overrides[get_action_recommendation_service] = lambda: ActionRecommendationService(repo)
    app.dependency_overrides[get_action_approval_service] = lambda: ActionApprovalService(repo)
    app.dependency_overrides[get_action_execution_service] = lambda: ActionExecutionService(repo)
    return TestClient(app)


def test_approve_action_and_prevent_duplicate_approval() -> None:
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _build_client(repo)

    rec = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action")
    action_id = rec.json()["action"]["id"]

    a1 = client.post(
        f"/api/v1/actions/{action_id}/approve",
        json={"reason": "Verified lead details"},
        headers={"X-Dev-Actor-Id": "alice"},
    )
    assert a1.status_code == 200
    assert a1.json()["status"] == ActionStatus.APPROVED.value
    assert a1.json()["approved_by"] == "dev:alice"
    assert a1.json()["approved_at"] is not None

    # Duplicate approval must fail with 409
    a2 = client.post(f"/api/v1/actions/{action_id}/approve")
    assert a2.status_code == 409


def test_reject_action_requires_reason_and_blocks_approval_and_execution() -> None:
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _build_client(repo)

    action_id = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action").json()["action"]["id"]

    # Blank/short reason rejected with 422
    bad = client.post(f"/api/v1/actions/{action_id}/reject", json={"reason": "  "})
    assert bad.status_code == 422

    # Valid rejection
    rej = client.post(
        f"/api/v1/actions/{action_id}/reject",
        json={"reason": "Duplicate account already handled"},
        headers={"X-Dev-Actor-Id": "bob"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == ActionStatus.REJECTED.value
    assert rej.json()["rejected_by"] == "dev:bob"
    assert rej.json()["rejection_reason"] == "Duplicate account already handled"

    # Approval after rejection must fail
    assert client.post(f"/api/v1/actions/{action_id}/approve").status_code == 409
    # Execution of rejected action must fail
    assert client.post(f"/api/v1/actions/{action_id}/execute").status_code == 409


def test_execution_before_approval_returns_409() -> None:
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _build_client(repo)

    action_id = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action").json()["action"]["id"]
    resp = client.post(f"/api/v1/actions/{action_id}/execute")
    assert resp.status_code == 409


def test_dev_actor_header_is_blocked_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _build_client(repo)

    resp = client.post(
        f"/api/v1/leads/{lead.lead_id}/recommend-action",
        headers={"X-Dev-Actor-Id": "spoofed_admin"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "authentication_required"
