"""Tests for Step 5 persistence, transition history, audit events, and listing endpoints."""

from __future__ import annotations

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


def test_full_action_lifecycle_persistence_transitions_and_audit_events() -> None:
    repo = InMemoryLeadRepository()
    lead, _ = _seed_lead_and_score(repo)
    client = _build_client(repo)

    # 1. Recommend
    rec = client.post(f"/api/v1/leads/{lead.lead_id}/recommend-action")
    assert rec.status_code == 200
    action_id = rec.json()["action"]["id"]

    # 2. Appears in /actions/pending and /leads/{lead_id}/actions
    pending = client.get("/api/v1/actions/pending")
    assert pending.status_code == 200
    assert pending.json()["total"] == 1
    assert pending.json()["actions"][0]["id"] == action_id

    lead_actions = client.get(f"/api/v1/leads/{lead.lead_id}/actions")
    assert lead_actions.status_code == 200
    assert lead_actions.json()["total"] == 1

    # 3. Approve -> Execute
    assert client.post(f"/api/v1/actions/{action_id}/approve").status_code == 200
    exec_resp = client.post(f"/api/v1/actions/{action_id}/execute")
    assert exec_resp.status_code == 200
    assert exec_resp.json()["action"]["status"] == ActionStatus.EXECUTED.value
    assert exec_resp.json()["action"]["execution_result"] is not None

    # 4. No longer in /actions/pending
    assert client.get("/api/v1/actions/pending").json()["total"] == 0

    # 5. Full append-only transition history on GET /actions/{action_id}
    detail = client.get(f"/api/v1/actions/{action_id}")
    assert detail.status_code == 200
    transitions = detail.json()["transitions"]
    assert [t["to_status"] for t in transitions] == [
        "PENDING_APPROVAL",
        "APPROVED",
        "EXECUTING",
        "EXECUTED",
    ]

    # 6. Corresponding lead_events recorded
    events = [e.event_type for e in repo.list_events(lead.lead_id)]
    assert events == [
        "action_recommended",
        "action_approved",
        "action_execution_started",
        "action_executed",
    ]


def test_cancelled_action_cannot_be_executed() -> None:
    repo = InMemoryLeadRepository()
    lead, score = _seed_lead_and_score(repo)
    action = ActionRecommendationService(repo).recommend(lead, score).action
    approval = ActionApprovalService(repo)
    execution = ActionExecutionService(repo)

    cancelled = approval.cancel(action.id, actor_id="dev:rev", reason="Lead withdrew")
    assert cancelled.status == ActionStatus.CANCELLED

    try:
        execution.execute(action.id, actor_id="dev:rev")
        raise AssertionError("Expected InvalidActionTransitionError for CANCELLED action")
    except Exception as exc:
        assert "APPROVED" in str(exc)


def test_migration_004_enforces_state_machine_security_and_constraints() -> None:
    from pathlib import Path

    sql = Path("supabase/migrations/004_create_lead_actions.sql").read_text(encoding="utf-8")

    # 1. State machine enforced inside PostgreSQL with SQLSTATE 23514
    assert "ERRCODE = '23514'" in sql
    assert "p_expected_from_status = 'PENDING_APPROVAL'" in sql
    assert "p_expected_from_status = 'APPROVED'" in sql
    assert "p_expected_from_status = 'EXECUTING'" in sql

    # 2. Secured SECURITY DEFINER with empty search_path and restricted EXECUTE
    assert "SECURITY DEFINER" in sql
    assert "SET search_path = ''" in sql
    assert "FROM PUBLIC, anon, authenticated;" in sql

    # 3. DB-level CHECK constraints for approval, rejection, and execution integrity
    assert "chk_action_approved_metadata" in sql
    assert "chk_action_rejected_metadata" in sql
    assert "chk_action_executing_requires_approval" in sql
    assert "chk_action_executed_requires_result" in sql
    assert "chk_action_rejected_never_executed" in sql

    # 4. No direct UPDATE grant on lead_actions and NO direct INSERT on lead_action_transitions
    assert "GRANT SELECT, INSERT ON public.lead_actions TO service_role;" in sql
    assert "GRANT SELECT, INSERT, UPDATE ON public.lead_actions" not in sql
    assert "REVOKE INSERT, UPDATE, DELETE ON public.lead_action_transitions FROM service_role;" in sql
    assert "GRANT SELECT ON public.lead_action_transitions TO service_role;" in sql

    # 5. BEFORE INSERT initial-state trigger & AFTER INSERT transition trigger present
    assert "trg_enforce_lead_action_initial_state" in sql
    assert "trg_record_initial_lead_action_transition" in sql
    assert "NEW.approval_required IS DISTINCT FROM TRUE" in sql


def test_direct_insert_with_executed_approved_or_prefilled_metadata_is_blocked() -> None:
    from datetime import datetime, timezone
    from uuid import uuid4

    import pytest

    from app.repositories.exceptions import RepositoryError
    from app.schemas.actions import ActionChannel, ActionPriority, ActionType, LeadActionRecord

    repo = InMemoryLeadRepository()
    lead, score = _seed_lead_and_score(repo)
    now = datetime.now(timezone.utc)

    base = dict(
        id=str(uuid4()),
        lead_id=lead.lead_id,
        score_id=score.id,
        action_type=ActionType.PRIORITY_FOLLOW_UP,
        recommended_channel=ActionChannel.CRM,
        priority=ActionPriority.HIGH,
        recommendation_reason="Attempted bypass",
        idempotency_key="bypass_1",
        rule_version="action-routing-v1.0.0",
        created_at=now,
        updated_at=now,
    )

    # 1. Direct INSERT with status=EXECUTED blocked
    with pytest.raises(RepositoryError, match="PENDING_APPROVAL"):
        repo.create_action(LeadActionRecord(**base, status=ActionStatus.EXECUTED))

    # 2. Direct INSERT with status=APPROVED blocked
    with pytest.raises(RepositoryError, match="PENDING_APPROVAL"):
        repo.create_action(LeadActionRecord(**base, status=ActionStatus.APPROVED))

    # 3. Direct INSERT with pre-populated approval metadata blocked
    with pytest.raises(RepositoryError, match="pre-populate"):
        repo.create_action(
            LeadActionRecord(
                **base,
                status=ActionStatus.PENDING_APPROVAL,
                approved_by="dev:attacker",
                approved_at=now,
            )
        )

    # 4. Direct INSERT with approval_required=False blocked
    with pytest.raises(RepositoryError, match="require approval"):
        repo.create_action(
            LeadActionRecord(
                **base,
                status=ActionStatus.PENDING_APPROVAL,
                approval_required=False,
            )
        )

    # 5. Legitimate PENDING_APPROVAL creation with approval_required=True succeeds
    legit = LeadActionRecord(**base, status=ActionStatus.PENDING_APPROVAL, approval_required=True)
    created = repo.create_action(legit)
    assert created.status == ActionStatus.PENDING_APPROVAL
    assert created.approval_required is True
    assert len(repo.list_action_transitions(created.id)) == 1
