"""In-memory implementation of LeadRepository for automated tests and local dev."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from app.repositories.base import LeadRepository
from app.repositories.exceptions import (
    DuplicateActionError,
    DuplicateLeadError,
    RepositoryError,
)
from app.schemas.actions import (
    ActionStatus,
    ActionTransitionRecord,
    LeadActionRecord,
)
from app.schemas.events import LeadEventRecord, StoredQualificationRecord
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import LeadQualificationResult
from app.schemas.scoring import ICPProfile, ScoringResult, StoredScoreRecord


class InMemoryLeadRepository(LeadRepository):
    """In-memory CRM store supporting leads, qualification history, and audit events."""

    def __init__(self) -> None:
        self._leads_by_id: dict[str, CanonicalLead] = {}
        self._source_external_index: dict[tuple[LeadSource, str], str] = {}
        self._qualifications_by_lead: dict[str, list[StoredQualificationRecord]] = {}
        self._scores_by_lead: dict[str, list[StoredScoreRecord]] = {}
        self._icp_profiles_by_id: dict[str, ICPProfile] = {}
        self._actions_by_id: dict[str, LeadActionRecord] = {}
        self._action_id_by_idempotency: dict[str, str] = {}
        self._action_transitions: dict[str, list[ActionTransitionRecord]] = {}
        self._action_lock = Lock()
        self._events_by_lead: dict[str, list[LeadEventRecord]] = {}

    def save(self, lead: CanonicalLead) -> CanonicalLead:
        external_id = lead.source_metadata.get("external_lead_id")
        if isinstance(external_id, str) and external_id:
            key = (lead.source, external_id)
            if key in self._source_external_index:
                raise DuplicateLeadError(
                    f"Duplicate lead for source '{lead.source.value}' and external_id '{external_id}'."
                )
            self._source_external_index[key] = lead.lead_id
        self._leads_by_id[lead.lead_id] = lead
        return lead

    def get_by_id(self, lead_id: str) -> CanonicalLead | None:
        return self._leads_by_id.get(lead_id)

    def get_by_source_and_external_id(
        self,
        source: LeadSource,
        external_lead_id: str,
    ) -> CanonicalLead | None:
        lead_id = self._source_external_index.get((source, external_lead_id))
        if lead_id is None:
            return None
        return self._leads_by_id.get(lead_id)

    def find_by_normalized_email(self, normalized_email: str) -> list[CanonicalLead]:
        return [
            lead
            for lead in self._leads_by_id.values()
            if lead.email is not None and lead.email == normalized_email
        ]

    def find_by_normalized_phone(self, normalized_phone: str) -> list[CanonicalLead]:
        return [
            lead
            for lead in self._leads_by_id.values()
            if lead.phone is not None and lead.phone == normalized_phone
        ]

    def list_all(self) -> list[CanonicalLead]:
        return list(self._leads_by_id.values())

    def save_qualification(
        self,
        lead_id: str,
        qualification: LeadQualificationResult,
    ) -> StoredQualificationRecord:
        record = StoredQualificationRecord(
            id=str(uuid4()),
            lead_id=lead_id,
            created_at=datetime.now(timezone.utc),
            **qualification.model_dump(),
        )
        self._qualifications_by_lead.setdefault(lead_id, []).append(record)
        return record

    def list_qualifications(self, lead_id: str) -> list[StoredQualificationRecord]:
        return list(self._qualifications_by_lead.get(lead_id, []))

    def get_latest_successful_qualification(
        self,
        lead_id: str,
    ) -> StoredQualificationRecord | None:
        records = [
            r
            for r in self._qualifications_by_lead.get(lead_id, [])
            if r.qualification_status == "success"
        ]
        return records[-1] if records else None

    def save_score(self, scoring: ScoringResult) -> StoredScoreRecord:
        record = StoredScoreRecord(
            id=str(uuid4()),
            created_at=datetime.now(timezone.utc),
            **scoring.model_dump(),
        )
        self._scores_by_lead.setdefault(scoring.lead_id, []).append(record)
        return record

    def list_scores(self, lead_id: str) -> list[StoredScoreRecord]:
        return list(self._scores_by_lead.get(lead_id, []))

    def get_latest_score(self, lead_id: str) -> StoredScoreRecord | None:
        scores = self._scores_by_lead.get(lead_id, [])
        return scores[-1] if scores else None

    def create_action(
        self,
        action: LeadActionRecord,
        *,
        actor_id: str | None = None,
    ) -> LeadActionRecord:
        if action.status != ActionStatus.PENDING_APPROVAL:
            raise RepositoryError(
                f"New lead_actions must start in PENDING_APPROVAL (got {action.status.value})."
            )
        if action.approval_required is not True:
            raise RepositoryError("All new lead actions must require approval.")
        if any(
            v is not None
            for v in (
                action.approved_by,
                action.approved_at,
                action.rejected_by,
                action.rejected_at,
                action.rejection_reason,
                action.execution_result,
            )
        ):
            raise RepositoryError(
                "New lead_actions must not pre-populate approval, rejection, or execution metadata."
            )
        with self._action_lock:
            if action.idempotency_key in self._action_id_by_idempotency:
                raise DuplicateActionError(
                    f"Action with idempotency_key '{action.idempotency_key}' already exists."
                )
            self._actions_by_id[action.id] = action
            self._action_id_by_idempotency[action.idempotency_key] = action.id
            now = action.created_at
            transition = ActionTransitionRecord(
                id=str(uuid4()),
                action_id=action.id,
                from_status=None,
                to_status=action.status,
                actor_id=actor_id,
                reason=action.recommendation_reason,
                transition_metadata={"rule_version": action.rule_version},
                created_at=now,
            )
            self._action_transitions.setdefault(action.id, []).append(transition)
            self.record_event(
                lead_id=action.lead_id,
                event_type="action_recommended",
                event_data={
                    "action_id": action.id,
                    "action_type": action.action_type.value,
                    "priority": action.priority.value,
                    "to_status": action.status.value,
                    "rule_version": action.rule_version,
                },
            )
            return action

    def get_action(self, action_id: str) -> LeadActionRecord | None:
        return self._actions_by_id.get(action_id)

    def get_action_by_idempotency_key(self, idempotency_key: str) -> LeadActionRecord | None:
        action_id = self._action_id_by_idempotency.get(idempotency_key)
        return self._actions_by_id.get(action_id) if action_id else None

    def list_actions_for_lead(self, lead_id: str) -> list[LeadActionRecord]:
        return [a for a in self._actions_by_id.values() if a.lead_id == lead_id]

    def list_pending_actions(self) -> list[LeadActionRecord]:
        return [
            a for a in self._actions_by_id.values() if a.status == ActionStatus.PENDING_APPROVAL
        ]

    def list_all_actions(self) -> list[LeadActionRecord]:
        return sorted(
            self._actions_by_id.values(),
            key=lambda a: a.created_at,
            reverse=True,
        )

    def list_recent_events(self, limit: int = 25) -> list[LeadEventRecord]:
        all_events = [e for events in self._events_by_lead.values() for e in events]
        all_events.sort(key=lambda e: e.created_at, reverse=True)
        return all_events[:limit]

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
        with self._action_lock:
            current = self._actions_by_id.get(action_id)
            if current is None or current.status != expected_from_status:
                return None

            now = datetime.now(timezone.utc)
            updates: dict[str, Any] = {
                "status": to_status,
                "updated_at": now,
            }
            if to_status == ActionStatus.APPROVED:
                updates["approved_by"] = actor_id
                updates["approved_at"] = now
            elif to_status == ActionStatus.REJECTED:
                updates["rejected_by"] = actor_id
                updates["rejected_at"] = now
                updates["rejection_reason"] = reason
            if execution_result is not None:
                updates["execution_result"] = execution_result

            updated = current.model_copy(update=updates)
            self._actions_by_id[action_id] = updated

            transition = ActionTransitionRecord(
                id=str(uuid4()),
                action_id=action_id,
                from_status=expected_from_status,
                to_status=to_status,
                actor_id=actor_id,
                reason=reason,
                transition_metadata=transition_metadata or {},
                created_at=now,
            )
            self._action_transitions.setdefault(action_id, []).append(transition)

            self.record_event(
                lead_id=updated.lead_id,
                event_type=event_type,
                event_data={
                    "action_id": updated.id,
                    "from_status": expected_from_status.value,
                    "to_status": to_status.value,
                    "actor_id": actor_id,
                    "reason": reason,
                    "metadata": transition_metadata or {},
                },
            )
            return updated

    def list_action_transitions(self, action_id: str) -> list[ActionTransitionRecord]:
        return list(self._action_transitions.get(action_id, []))

    def save_icp_profile(self, profile: ICPProfile) -> ICPProfile:
        self._icp_profiles_by_id[profile.profile_id] = profile
        return profile

    def get_icp_profile(self, profile_id: str) -> ICPProfile | None:
        return self._icp_profiles_by_id.get(profile_id)

    def list_icp_profiles(self) -> list[ICPProfile]:
        return list(self._icp_profiles_by_id.values())

    def record_event(
        self,
        lead_id: str,
        event_type: str,
        event_data: dict[str, Any] | None = None,
    ) -> LeadEventRecord:
        record = LeadEventRecord(
            id=str(uuid4()),
            lead_id=lead_id,
            event_type=event_type,
            event_data=event_data or {},
            created_at=datetime.now(timezone.utc),
        )
        self._events_by_lead.setdefault(lead_id, []).append(record)
        return record

    def list_events(self, lead_id: str) -> list[LeadEventRecord]:
        return list(self._events_by_lead.get(lead_id, []))

    def clear(self) -> None:
        self._leads_by_id.clear()
        self._source_external_index.clear()
        self._qualifications_by_lead.clear()
        self._scores_by_lead.clear()
        self._icp_profiles_by_id.clear()
        self._actions_by_id.clear()
        self._action_id_by_idempotency.clear()
        self._action_transitions.clear()
        self._events_by_lead.clear()
