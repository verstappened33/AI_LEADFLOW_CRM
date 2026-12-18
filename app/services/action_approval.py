"""Human Approval & Rejection service for Step 5."""

from __future__ import annotations

from app.repositories.base import LeadRepository
from app.schemas.actions import ALLOWED_TRANSITIONS, ActionStatus, LeadActionRecord


class ActionNotFoundError(Exception):
    """Raised when an action ID does not exist."""


class InvalidActionTransitionError(Exception):
    """Raised when a requested state transition is not permitted or conflicted concurrently."""


class ActionApprovalService:
    """Enforces the action state machine for human approval, rejection, and cancellation."""

    def __init__(self, repository: LeadRepository) -> None:
        self._repository = repository

    def approve(
        self,
        action_id: str,
        *,
        actor_id: str,
        reason: str | None = None,
    ) -> LeadActionRecord:
        return self._transition(
            action_id=action_id,
            to_status=ActionStatus.APPROVED,
            actor_id=actor_id,
            reason=reason,
            event_type="action_approved",
        )

    def reject(
        self,
        action_id: str,
        *,
        actor_id: str,
        reason: str,
    ) -> LeadActionRecord:
        return self._transition(
            action_id=action_id,
            to_status=ActionStatus.REJECTED,
            actor_id=actor_id,
            reason=reason,
            event_type="action_rejected",
        )

    def cancel(
        self,
        action_id: str,
        *,
        actor_id: str,
        reason: str | None = None,
    ) -> LeadActionRecord:
        return self._transition(
            action_id=action_id,
            to_status=ActionStatus.CANCELLED,
            actor_id=actor_id,
            reason=reason,
            event_type="action_cancelled",
        )

    def _transition(
        self,
        *,
        action_id: str,
        to_status: ActionStatus,
        actor_id: str,
        reason: str | None,
        event_type: str,
    ) -> LeadActionRecord:
        current = self._repository.get_action(action_id)
        if current is None:
            raise ActionNotFoundError(f"Action '{action_id}' was not found.")

        if to_status not in ALLOWED_TRANSITIONS.get(current.status, set()):
            raise InvalidActionTransitionError(
                f"Cannot transition action '{action_id}' from {current.status.value} to {to_status.value}."
            )

        updated = self._repository.transition_action(
            action_id,
            expected_from_status=current.status,
            to_status=to_status,
            actor_id=actor_id,
            reason=reason,
            event_type=event_type,
        )
        if updated is None:
            raise InvalidActionTransitionError(
                f"Concurrent state change prevented transitioning action '{action_id}' "
                f"from {current.status.value} to {to_status.value}."
            )
        return updated
