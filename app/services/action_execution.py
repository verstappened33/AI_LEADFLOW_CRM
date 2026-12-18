"""Atomic Action Execution Service for Step 5."""

from __future__ import annotations

from app.actions.adapters.base import (
    ActionExecutionAdapter,
    AdapterExecutionError,
    AdapterTimeoutError,
)
from app.actions.adapters.crm_task import CRMTaskAdapter
from app.actions.adapters.email_draft import EmailDraftAdapter
from app.actions.adapters.manual_followup import ManualFollowUpAdapter
from app.repositories.base import LeadRepository
from app.schemas.actions import (
    ActionChannel,
    ActionStatus,
    ExecuteActionResponse,
    LeadActionRecord,
)
from app.services.action_approval import (
    ActionNotFoundError,
    InvalidActionTransitionError,
)


class ActionExecutionService:
    """Claims APPROVED actions atomically (APPROVED -> EXECUTING) and runs the appropriate adapter."""

    def __init__(
        self,
        repository: LeadRepository,
        adapters: dict[ActionChannel, ActionExecutionAdapter] | None = None,
    ) -> None:
        self._repository = repository
        self._adapters: dict[ActionChannel, ActionExecutionAdapter] = adapters or {
            ActionChannel.MANUAL: ManualFollowUpAdapter(),
            ActionChannel.CRM: CRMTaskAdapter(),
            ActionChannel.EMAIL: EmailDraftAdapter(),
            ActionChannel.NONE: ManualFollowUpAdapter(),
        }

    def execute(
        self,
        action_id: str,
        *,
        actor_id: str,
    ) -> ExecuteActionResponse:
        action = self._repository.get_action(action_id)
        if action is None:
            raise ActionNotFoundError(f"Action '{action_id}' was not found.")

        if action.status != ActionStatus.APPROVED:
            raise InvalidActionTransitionError(
                f"Action '{action_id}' must be APPROVED before execution (current status: {action.status.value})."
            )

        lead = self._repository.get_by_id(action.lead_id)
        if lead is None:
            raise ActionNotFoundError(f"Lead '{action.lead_id}' for action '{action_id}' was not found.")

        # 1. Atomic claim: APPROVED -> EXECUTING (prevents concurrent double-execution)
        claimed = self._repository.transition_action(
            action_id,
            expected_from_status=ActionStatus.APPROVED,
            to_status=ActionStatus.EXECUTING,
            actor_id=actor_id,
            reason="Claimed for execution.",
            event_type="action_execution_started",
        )
        if claimed is None:
            raise InvalidActionTransitionError(
                f"Action '{action_id}' could not be claimed for execution (already claimed or status changed)."
            )

        adapter = self._adapters.get(claimed.recommended_channel) or self._adapters[ActionChannel.MANUAL]

        # 2. Execute adapter and record terminal outcome
        try:
            result = adapter.execute(lead, claimed)
        except AdapterTimeoutError as exc:
            updated = self._finalize(
                action_id=action_id,
                to_status=ActionStatus.EXECUTION_UNKNOWN,
                actor_id=actor_id,
                reason=str(exc),
                event_type="action_execution_unknown",
                execution_result={
                    "adapter_name": adapter.adapter_name,
                    "status": "unknown",
                    "error": str(exc),
                },
            )
            return ExecuteActionResponse(action=updated, execution_result=None)
        except (AdapterExecutionError, Exception) as exc:
            updated = self._finalize(
                action_id=action_id,
                to_status=ActionStatus.FAILED,
                actor_id=actor_id,
                reason=str(exc),
                event_type="action_execution_failed",
                execution_result={
                    "adapter_name": adapter.adapter_name,
                    "status": "failed",
                    "error": str(exc),
                },
            )
            return ExecuteActionResponse(action=updated, execution_result=None)

        updated = self._finalize(
            action_id=action_id,
            to_status=ActionStatus.EXECUTED,
            actor_id=actor_id,
            reason=f"Executed via {result.adapter_name} ({result.execution_reference}).",
            event_type="action_executed",
            execution_result=result.model_dump(mode="json"),
        )
        return ExecuteActionResponse(action=updated, execution_result=result)

    def _finalize(
        self,
        *,
        action_id: str,
        to_status: ActionStatus,
        actor_id: str,
        reason: str,
        event_type: str,
        execution_result: dict,
    ) -> LeadActionRecord:
        updated = self._repository.transition_action(
            action_id,
            expected_from_status=ActionStatus.EXECUTING,
            to_status=to_status,
            actor_id=actor_id,
            reason=reason,
            event_type=event_type,
            execution_result=execution_result,
        )
        if updated is None:
            raise InvalidActionTransitionError(
                f"Failed to finalize execution of action '{action_id}' to {to_status.value}."
            )
        return updated
