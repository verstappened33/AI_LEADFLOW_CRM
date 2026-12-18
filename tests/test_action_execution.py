"""Tests for atomic action execution, adapters, failures, timeouts, and concurrency (Step 5)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.actions.adapters.base import (
    ActionExecutionAdapter,
    AdapterExecutionError,
    AdapterTimeoutError,
)
from app.repositories.memory import InMemoryLeadRepository
from app.schemas.actions import ActionChannel, ActionStatus, AdapterExecutionResult, LeadActionRecord
from app.schemas.lead import CanonicalLead
from app.schemas.scoring import LeadClassification
from app.services.action_approval import ActionApprovalService, InvalidActionTransitionError
from app.services.action_execution import ActionExecutionService
from app.services.action_recommendation import ActionRecommendationService
from tests.test_action_recommendation import _seed_lead_and_score


class _FailingAdapter(ActionExecutionAdapter):
    @property
    def adapter_name(self) -> str:
        return "failing_adapter"

    def execute(self, lead: CanonicalLead, action: LeadActionRecord) -> AdapterExecutionResult:
        raise AdapterExecutionError("Simulated adapter failure")


class _TimeoutAdapter(ActionExecutionAdapter):
    @property
    def adapter_name(self) -> str:
        return "timeout_adapter"

    def execute(self, lead: CanonicalLead, action: LeadActionRecord) -> AdapterExecutionResult:
        raise AdapterTimeoutError("External call timed out after submission")


def test_execute_crm_task_email_draft_and_manual_followup_adapters() -> None:
    # 1. HOT -> CRMTaskAdapter
    repo1 = InMemoryLeadRepository()
    lead1, score1 = _seed_lead_and_score(repo1, classification=LeadClassification.HOT, score=90)
    a1 = ActionRecommendationService(repo1).recommend(lead1, score1).action
    ActionApprovalService(repo1).approve(a1.id, actor_id="dev:rev")
    res1 = ActionExecutionService(repo1).execute(a1.id, actor_id="dev:rev")
    assert res1.action.status == ActionStatus.EXECUTED
    assert res1.execution_result is not None
    assert res1.execution_result.adapter_name == "crm_task_adapter"
    assert res1.execution_result.metadata["external_message_sent"] is False

    # 2. WARM -> EmailDraftAdapter (draft only, never sends email)
    repo2 = InMemoryLeadRepository()
    lead2, score2 = _seed_lead_and_score(
        repo2, classification=LeadClassification.WARM, score=65, buying_readiness=55, business_fit=10
    )
    a2 = ActionRecommendationService(repo2).recommend(lead2, score2).action
    ActionApprovalService(repo2).approve(a2.id, actor_id="dev:rev")
    res2 = ActionExecutionService(repo2).execute(a2.id, actor_id="dev:rev")
    assert res2.action.status == ActionStatus.EXECUTED
    assert res2.execution_result is not None
    assert res2.execution_result.adapter_name == "email_draft_adapter"
    assert res2.execution_result.metadata["draft_only"] is True
    assert res2.execution_result.metadata["email_sent"] is False

    # 3. COLD -> ManualFollowUpAdapter
    repo3 = InMemoryLeadRepository()
    lead3, score3 = _seed_lead_and_score(
        repo3, classification=LeadClassification.COLD, score=30, buying_readiness=20, business_fit=10
    )
    a3 = ActionRecommendationService(repo3).recommend(lead3, score3).action
    ActionApprovalService(repo3).approve(a3.id, actor_id="dev:rev")
    res3 = ActionExecutionService(repo3).execute(a3.id, actor_id="dev:rev")
    assert res3.action.status == ActionStatus.EXECUTED
    assert res3.execution_result is not None
    assert res3.execution_result.adapter_name == "manual_followup_adapter"


def test_adapter_failure_marks_action_failed() -> None:
    repo = InMemoryLeadRepository()
    lead, score = _seed_lead_and_score(repo)
    action = ActionRecommendationService(repo).recommend(lead, score).action
    ActionApprovalService(repo).approve(action.id, actor_id="dev:rev")

    exec_service = ActionExecutionService(repo, adapters={ActionChannel.CRM: _FailingAdapter()})
    res = exec_service.execute(action.id, actor_id="dev:rev")

    assert res.action.status == ActionStatus.FAILED
    assert res.execution_result is None
    events = [e.event_type for e in repo.list_events(lead.lead_id)]
    assert "action_execution_failed" in events


def test_adapter_timeout_marks_execution_unknown_and_blocks_blind_retry() -> None:
    repo = InMemoryLeadRepository()
    lead, score = _seed_lead_and_score(repo)
    action = ActionRecommendationService(repo).recommend(lead, score).action
    ActionApprovalService(repo).approve(action.id, actor_id="dev:rev")

    exec_service = ActionExecutionService(repo, adapters={ActionChannel.CRM: _TimeoutAdapter()})
    res = exec_service.execute(action.id, actor_id="dev:rev")

    assert res.action.status == ActionStatus.EXECUTION_UNKNOWN
    events = [e.event_type for e in repo.list_events(lead.lead_id)]
    assert "action_execution_unknown" in events

    # Blind retry must be rejected
    try:
        exec_service.execute(action.id, actor_id="dev:rev")
        raise AssertionError("Expected InvalidActionTransitionError on EXECUTION_UNKNOWN retry")
    except InvalidActionTransitionError:
        pass


def test_concurrent_execution_allows_only_one_winner() -> None:
    repo = InMemoryLeadRepository()
    lead, score = _seed_lead_and_score(repo)
    action = ActionRecommendationService(repo).recommend(lead, score).action
    ActionApprovalService(repo).approve(action.id, actor_id="dev:rev")
    exec_service = ActionExecutionService(repo)

    def _attempt() -> str:
        try:
            exec_service.execute(action.id, actor_id="dev:worker")
            return "executed"
        except InvalidActionTransitionError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: _attempt(), range(5)))

    assert results.count("executed") == 1
    assert results.count("conflict") == 4
