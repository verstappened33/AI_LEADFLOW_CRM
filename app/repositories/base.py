"""Abstract repository interface for persistent CRM storage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.schemas.actions import (
    ActionStatus,
    ActionTransitionRecord,
    LeadActionRecord,
)
from app.schemas.events import LeadEventRecord, StoredQualificationRecord
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import LeadQualificationResult
from app.schemas.scoring import ICPProfile, ScoringResult, StoredScoreRecord


class LeadRepository(ABC):
    """Abstract interface for storing and querying leads, qualifications, and events."""

    @abstractmethod
    def save(self, lead: CanonicalLead) -> CanonicalLead:
        """Persist a canonical lead and return the stored record.

        Raises:
            DuplicateLeadError: If (source, external_id) already exists.
            RepositoryError: On database/storage failures.
        """

    @abstractmethod
    def get_by_id(self, lead_id: str) -> CanonicalLead | None:
        """Return an existing lead by its internal lead_id, if any."""

    @abstractmethod
    def get_by_source_and_external_id(
        self,
        source: LeadSource,
        external_lead_id: str,
    ) -> CanonicalLead | None:
        """Return an existing lead matching both source and external_lead_id, if any."""

    @abstractmethod
    def find_by_normalized_email(self, normalized_email: str) -> list[CanonicalLead]:
        """Return all stored leads with the given normalized email."""

    @abstractmethod
    def find_by_normalized_phone(self, normalized_phone: str) -> list[CanonicalLead]:
        """Return all stored leads with the given normalized phone."""

    @abstractmethod
    def list_all(self) -> list[CanonicalLead]:
        """Return all stored leads."""

    @abstractmethod
    def save_qualification(
        self,
        lead_id: str,
        qualification: LeadQualificationResult,
    ) -> StoredQualificationRecord:
        """Persist a qualification result for a lead (preserving requalification history)."""

    @abstractmethod
    def list_qualifications(self, lead_id: str) -> list[StoredQualificationRecord]:
        """Return all stored qualification records for a lead."""

    @abstractmethod
    def get_latest_successful_qualification(
        self,
        lead_id: str,
    ) -> StoredQualificationRecord | None:
        """Return the most recent successful qualification for a lead, if any."""

    @abstractmethod
    def save_score(self, scoring: ScoringResult) -> StoredScoreRecord:
        """Persist a scoring result for a lead (preserving scoring history)."""

    @abstractmethod
    def list_scores(self, lead_id: str) -> list[StoredScoreRecord]:
        """Return all stored scoring records for a lead."""

    @abstractmethod
    def get_latest_score(self, lead_id: str) -> StoredScoreRecord | None:
        """Return the most recent scoring record for a lead, if any."""

    @abstractmethod
    def create_action(
        self,
        action: LeadActionRecord,
        *,
        actor_id: str | None = None,
    ) -> LeadActionRecord:
        """Persist a new action, its initial transition, and action_recommended event."""

    @abstractmethod
    def get_action(self, action_id: str) -> LeadActionRecord | None:
        """Return a stored action by ID, if any."""

    @abstractmethod
    def get_action_by_idempotency_key(self, idempotency_key: str) -> LeadActionRecord | None:
        """Return a stored action by idempotency_key, if any."""

    @abstractmethod
    def list_actions_for_lead(self, lead_id: str) -> list[LeadActionRecord]:
        """Return all actions for a given lead."""

    @abstractmethod
    def list_pending_actions(self) -> list[LeadActionRecord]:
        """Return all actions currently in PENDING_APPROVAL status."""

    @abstractmethod
    def list_all_actions(self) -> list[LeadActionRecord]:
        """Return all actions across all leads."""

    @abstractmethod
    def list_recent_events(self, limit: int = 25) -> list[LeadEventRecord]:
        """Return the most recent audit events across all leads."""

    @abstractmethod
    def transition_action(
        self,
        action_id: str,
        *,
        expected_from_status: ActionStatus,
        to_status: ActionStatus,
        actor_id: str | None = None,
        reason: str | None = None,
        event_type: str,
        transition_metadata: dict[str, Any] | None = None,
        execution_result: dict[str, Any] | None = None,
    ) -> LeadActionRecord | None:
        """Atomically transition an action if and only if its current status matches expected_from_status.

        Returns the updated LeadActionRecord on success, or None if the conditional
        status check failed (concurrent modification or wrong current state).
        """

    @abstractmethod
    def list_action_transitions(self, action_id: str) -> list[ActionTransitionRecord]:
        """Return the append-only transition history for an action."""

    @abstractmethod
    def save_icp_profile(self, profile: ICPProfile) -> ICPProfile:
        """Persist or update an ICPProfile."""

    @abstractmethod
    def get_icp_profile(self, profile_id: str) -> ICPProfile | None:
        """Return a stored ICPProfile by ID, if any."""

    @abstractmethod
    def list_icp_profiles(self) -> list[ICPProfile]:
        """Return all stored ICPProfiles."""

    @abstractmethod
    def record_event(
        self,
        lead_id: str,
        event_type: str,
        event_data: dict[str, Any] | None = None,
    ) -> LeadEventRecord:
        """Append an audit event to lead_events."""

    @abstractmethod
    def list_events(self, lead_id: str) -> list[LeadEventRecord]:
        """Return all audit events recorded for a lead."""

    @abstractmethod
    def clear(self) -> None:
        """Remove all stored records (primarily for testing)."""
