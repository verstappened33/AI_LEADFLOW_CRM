"""Supabase PostgreSQL implementation of LeadRepository using the official SDK."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.repositories.base import LeadRepository
from app.repositories.exceptions import (
    DuplicateActionError,
    DuplicateLeadError,
    RepositoryConfigurationError,
    RepositoryError,
)
from app.schemas.actions import (
    ActionChannel,
    ActionPriority,
    ActionStatus,
    ActionTransitionRecord,
    ActionType,
    LeadActionRecord,
)
from app.schemas.events import LeadEventRecord, StoredQualificationRecord
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import LeadQualificationResult
from app.schemas.scoring import ICPProfile, ScoringResult, StoredScoreRecord


def _is_unique_violation(exc: Exception) -> bool:
    """Detect PostgreSQL 23505 unique constraint violations across SDK error shapes."""
    code = getattr(exc, "code", None)
    if str(code) == "23505":
        return True
    text = str(exc).lower()
    return "23505" in text or "duplicate key value violates unique constraint" in text


def _row_to_canonical_lead(row: dict[str, Any]) -> CanonicalLead:
    metadata = dict(row.get("source_metadata") or {})
    if row.get("external_id") and "external_lead_id" not in metadata:
        metadata["external_lead_id"] = row["external_id"]

    return CanonicalLead(
        lead_id=str(row["id"]),
        source=LeadSource(row["source"]),
        name=row["name"],
        email=row.get("email"),
        phone=row.get("phone"),
        company=row.get("company"),
        message=row.get("message"),
        source_metadata=metadata,
        created_at=row["created_at"],
    )


def _row_to_qualification_record(row: dict[str, Any]) -> StoredQualificationRecord:
    return StoredQualificationRecord.model_validate(
        {
            "id": str(row["id"]),
            "lead_id": str(row["lead_id"]),
            "intent": row["intent"],
            "budget": row.get("budget"),
            "budget_status": row.get("budget_status"),
            "currency": row.get("currency"),
            "timeline": row.get("timeline"),
            "urgency": row["urgency"],
            "company_size": row.get("company_size"),
            "industry": row.get("industry"),
            "requirements": row.get("requirements") or [],
            "decision_maker_likelihood": row["decision_maker_likelihood"],
            "pain_points": row.get("pain_points") or [],
            "missing_information": row.get("missing_information") or [],
            "confidence": row["confidence"],
            "evidence": row.get("evidence") or [],
            "contradictions_detected": bool(row.get("contradictions_detected", False)),
            "contradiction_reasons": row.get("contradiction_reasons") or [],
            "conflicting_evidence": row.get("conflicting_evidence") or [],
            "reasoning": row["reasoning"],
            "prompt_version": row["prompt_version"],
            "qualification_status": row["qualification_status"],
            "created_at": row["created_at"],
        }
    )


def _row_to_event_record(row: dict[str, Any]) -> LeadEventRecord:
    return LeadEventRecord.model_validate(
        {
            "id": str(row["id"]),
            "lead_id": str(row["lead_id"]),
            "event_type": row["event_type"],
            "event_data": row.get("event_data") or {},
            "created_at": row["created_at"],
        }
    )


def _row_to_score_record(row: dict[str, Any]) -> StoredScoreRecord:
    return StoredScoreRecord.model_validate(
        {
            "id": str(row["id"]),
            "lead_id": str(row["lead_id"]),
            "score": row["score"],
            "classification": row["classification"],
            "buying_readiness_score": row["buying_readiness_score"],
            "business_fit_score": row["business_fit_score"],
            "factor_scores": row.get("factor_scores") or {},
            "maximum_factor_scores": {
                "buying_readiness": 25,
                "budget_readiness": 15,
                "timeline_and_urgency": 15,
                "business_fit": 20,
                "decision_authority": 10,
                "requirements_clarity": 10,
                "information_completeness": 5,
            },
            "factor_explanations": row.get("factor_explanations") or {},
            "qualification_confidence": row["qualification_confidence"],
            "review_required": row["review_required"],
            "review_reasons": row.get("review_reasons") or [],
            "icp_profile_id": str(row["icp_profile_id"]) if row.get("icp_profile_id") else None,
            "icp_snapshot": row.get("icp_snapshot"),
            "scoring_version": row["scoring_version"],
            "scored_at": row.get("created_at"),
            "created_at": row["created_at"],
        }
    )


def _row_to_icp_profile(row: dict[str, Any]) -> ICPProfile:
    return ICPProfile.model_validate(
        {
            "profile_id": str(row["id"]),
            "profile_name": row["profile_name"],
            "target_industries": row.get("target_industries") or [],
            "company_size_ranges": row.get("company_size_ranges") or [],
            "minimum_budget": row.get("minimum_budget"),
            "preferred_budget": row.get("preferred_budget"),
            "target_geographies": row.get("target_geographies") or [],
            "target_requirements": row.get("target_requirements") or [],
            "scoring_preferences": row.get("scoring_preferences") or {},
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )


def _row_to_action_record(row: dict[str, Any]) -> LeadActionRecord:
    return LeadActionRecord.model_validate(
        {
            "id": str(row["id"]),
            "lead_id": str(row["lead_id"]),
            "score_id": str(row["score_id"]),
            "action_type": ActionType(row["action_type"]),
            "recommended_channel": ActionChannel(row.get("recommended_channel") or "manual"),
            "priority": ActionPriority(row["priority"]),
            "status": ActionStatus(row["status"]),
            "recommendation_reason": row["recommendation_reason"],
            "action_payload": row.get("action_payload") or {},
            "approval_required": bool(row.get("approval_required", True)),
            "approved_by": row.get("approved_by"),
            "approved_at": row.get("approved_at"),
            "rejected_by": row.get("rejected_by"),
            "rejected_at": row.get("rejected_at"),
            "rejection_reason": row.get("rejection_reason"),
            "execution_result": row.get("execution_result"),
            "idempotency_key": row["idempotency_key"],
            "rule_version": row["rule_version"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )


def _row_to_transition_record(row: dict[str, Any]) -> ActionTransitionRecord:
    return ActionTransitionRecord.model_validate(
        {
            "id": str(row["id"]),
            "action_id": str(row["action_id"]),
            "from_status": ActionStatus(row["from_status"]) if row.get("from_status") else None,
            "to_status": ActionStatus(row["to_status"]),
            "actor_id": row.get("actor_id"),
            "reason": row.get("reason"),
            "transition_metadata": row.get("transition_metadata") or {},
            "created_at": row["created_at"],
        }
    )


class SupabaseLeadRepository(LeadRepository):
    """Persistent CRM repository backed by Supabase PostgreSQL.

    Reads backend-only credentials from environment variables:
    - SUPABASE_URL
    - SUPABASE_SERVICE_ROLE_KEY

    Never logs or returns credentials in exception messages.
    """

    def __init__(
        self,
        *,
        supabase_url: str | None = None,
        service_role_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        self._supabase_url = (
            supabase_url if supabase_url is not None else os.getenv("SUPABASE_URL")
        )
        self._service_role_key = (
            service_role_key
            if service_role_key is not None
            else os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        )
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        if not self._supabase_url or not self._supabase_url.strip():
            raise RepositoryConfigurationError(
                "SUPABASE_URL environment variable is required for SupabaseLeadRepository."
            )
        if not self._service_role_key or not self._service_role_key.strip():
            raise RepositoryConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY environment variable is required for SupabaseLeadRepository."
            )

        from supabase import create_client

        self._client = create_client(
            self._supabase_url.strip(),
            self._service_role_key.strip(),
        )
        return self._client

    def save(self, lead: CanonicalLead) -> CanonicalLead:
        client = self._get_client()
        external_id = lead.source_metadata.get("external_lead_id")
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "id": lead.lead_id,
            "source": lead.source.value,
            "external_id": str(external_id) if external_id else None,
            "name": lead.name,
            "email": lead.email,
            "phone": lead.phone,
            "company": lead.company,
            "message": lead.message,
            "source_metadata": lead.source_metadata,
            "created_at": lead.created_at.isoformat(),
            "updated_at": now_iso,
        }
        try:
            response = client.table("leads").insert(payload).execute()
            rows = response.data or []
            if rows:
                return _row_to_canonical_lead(rows[0])
            return lead
        except Exception as exc:
            if _is_unique_violation(exc):
                raise DuplicateLeadError(
                    f"Duplicate lead for source '{lead.source.value}' and external_id '{external_id}'."
                ) from exc
            raise RepositoryError("Failed to persist lead to Supabase.") from exc

    def get_by_id(self, lead_id: str) -> CanonicalLead | None:
        client = self._get_client()
        try:
            response = (
                client.table("leads")
                .select("*")
                .eq("id", lead_id)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_canonical_lead(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to retrieve lead from Supabase.") from exc

    def get_by_source_and_external_id(
        self,
        source: LeadSource,
        external_lead_id: str,
    ) -> CanonicalLead | None:
        client = self._get_client()
        try:
            response = (
                client.table("leads")
                .select("*")
                .eq("source", source.value)
                .eq("external_id", external_lead_id)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_canonical_lead(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to query lead by source and external_id.") from exc

    def find_by_normalized_email(self, normalized_email: str) -> list[CanonicalLead]:
        client = self._get_client()
        try:
            response = (
                client.table("leads")
                .select("*")
                .eq("email", normalized_email)
                .execute()
            )
            return [_row_to_canonical_lead(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to query leads by email.") from exc

    def find_by_normalized_phone(self, normalized_phone: str) -> list[CanonicalLead]:
        client = self._get_client()
        try:
            response = (
                client.table("leads")
                .select("*")
                .eq("phone", normalized_phone)
                .execute()
            )
            return [_row_to_canonical_lead(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to query leads by phone.") from exc

    def list_all(self) -> list[CanonicalLead]:
        client = self._get_client()
        try:
            response = client.table("leads").select("*").execute()
            return [_row_to_canonical_lead(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list leads from Supabase.") from exc

    def save_qualification(
        self,
        lead_id: str,
        qualification: LeadQualificationResult,
    ) -> StoredQualificationRecord:
        client = self._get_client()
        record_id = str(uuid4())
        created_at = datetime.now(timezone.utc)
        q_data = qualification.model_dump(mode="json")
        allowed_cols = {
            "intent",
            "budget",
            "currency",
            "timeline",
            "urgency",
            "company_size",
            "industry",
            "requirements",
            "decision_maker_likelihood",
            "pain_points",
            "missing_information",
            "confidence",
            "evidence",
            "reasoning",
            "prompt_version",
            "qualification_status",
        }
        payload = {
            "id": record_id,
            "lead_id": lead_id,
            **{k: v for k, v in q_data.items() if k in allowed_cols},
            "created_at": created_at.isoformat(),
        }
        try:
            response = client.table("lead_qualifications").insert(payload).execute()
            rows = response.data or []
            if rows:
                return _row_to_qualification_record(rows[0])
            return StoredQualificationRecord(
                id=record_id,
                lead_id=lead_id,
                created_at=created_at,
                **qualification.model_dump(),
            )
        except Exception as exc:
            raise RepositoryError("Failed to persist lead qualification to Supabase.") from exc

    def list_qualifications(self, lead_id: str) -> list[StoredQualificationRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_qualifications")
                .select("*")
                .eq("lead_id", lead_id)
                .order("created_at", desc=False)
                .execute()
            )
            return [_row_to_qualification_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list lead qualifications from Supabase.") from exc

    def get_latest_successful_qualification(
        self,
        lead_id: str,
    ) -> StoredQualificationRecord | None:
        client = self._get_client()
        try:
            response = (
                client.table("lead_qualifications")
                .select("*")
                .eq("lead_id", lead_id)
                .eq("qualification_status", "success")
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_qualification_record(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError(
                "Failed to retrieve latest successful qualification from Supabase."
            ) from exc

    def save_score(self, scoring: ScoringResult) -> StoredScoreRecord:
        client = self._get_client()
        record_id = str(uuid4())
        created_at = scoring.scored_at
        payload = {
            "id": record_id,
            "lead_id": scoring.lead_id,
            "score": scoring.score,
            "classification": scoring.classification.value,
            "buying_readiness_score": scoring.buying_readiness_score,
            "business_fit_score": scoring.business_fit_score,
            "factor_scores": scoring.factor_scores,
            "factor_explanations": scoring.factor_explanations,
            "qualification_confidence": scoring.qualification_confidence,
            "review_required": scoring.review_required,
            "review_reasons": scoring.review_reasons,
            "icp_profile_id": scoring.icp_profile_id,
            "icp_snapshot": scoring.icp_snapshot,
            "scoring_version": scoring.scoring_version,
            "created_at": created_at.isoformat(),
        }
        try:
            response = client.table("lead_scores").insert(payload).execute()
            rows = response.data or []
            if rows:
                return _row_to_score_record(rows[0])
            return StoredScoreRecord(
                id=record_id,
                created_at=created_at,
                **scoring.model_dump(),
            )
        except Exception as exc:
            raise RepositoryError("Failed to persist lead score to Supabase.") from exc

    def list_scores(self, lead_id: str) -> list[StoredScoreRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_scores")
                .select("*")
                .eq("lead_id", lead_id)
                .order("created_at", desc=False)
                .execute()
            )
            return [_row_to_score_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list lead scores from Supabase.") from exc

    def get_latest_score(self, lead_id: str) -> StoredScoreRecord | None:
        client = self._get_client()
        try:
            response = (
                client.table("lead_scores")
                .select("*")
                .eq("lead_id", lead_id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_score_record(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to retrieve latest lead score from Supabase.") from exc

    def create_action(
        self,
        action: LeadActionRecord,
        *,
        actor_id: str | None = None,
    ) -> LeadActionRecord:
        client = self._get_client()
        payload = {
            "id": action.id,
            "lead_id": action.lead_id,
            "score_id": action.score_id,
            "action_type": action.action_type.value,
            "recommended_channel": action.recommended_channel.value,
            "priority": action.priority.value,
            "status": action.status.value,
            "recommendation_reason": action.recommendation_reason,
            "action_payload": action.action_payload,
            "approval_required": action.approval_required,
            "idempotency_key": action.idempotency_key,
            "rule_version": action.rule_version,
            "created_at": action.created_at.isoformat(),
            "updated_at": action.updated_at.isoformat(),
        }
        try:
            response = client.table("lead_actions").insert(payload).execute()
            rows = response.data or []
            created = _row_to_action_record(rows[0]) if rows else action
        except Exception as exc:
            if _is_unique_violation(exc):
                raise DuplicateActionError(
                    f"Action with idempotency_key '{action.idempotency_key}' already exists."
                ) from exc
            raise RepositoryError("Failed to persist lead action to Supabase.") from exc

        try:
            # Initial transition in lead_action_transitions is appended atomically by
            # the DB AFTER INSERT SECURITY DEFINER trigger (service_role has no direct INSERT there).
            self.record_event(
                lead_id=created.lead_id,
                event_type="action_recommended",
                event_data={
                    "action_id": created.id,
                    "action_type": created.action_type.value,
                    "priority": created.priority.value,
                    "to_status": created.status.value,
                    "rule_version": created.rule_version,
                },
            )
        except Exception as exc:
            raise RepositoryError("Failed to record initial action event.") from exc
        return created

    def get_action(self, action_id: str) -> LeadActionRecord | None:
        client = self._get_client()
        try:
            response = (
                client.table("lead_actions")
                .select("*")
                .eq("id", action_id)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_action_record(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to retrieve lead action from Supabase.") from exc

    def get_action_by_idempotency_key(self, idempotency_key: str) -> LeadActionRecord | None:
        client = self._get_client()
        try:
            response = (
                client.table("lead_actions")
                .select("*")
                .eq("idempotency_key", idempotency_key)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_action_record(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to query lead action by idempotency_key.") from exc

    def list_actions_for_lead(self, lead_id: str) -> list[LeadActionRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_actions")
                .select("*")
                .eq("lead_id", lead_id)
                .order("created_at", desc=True)
                .execute()
            )
            return [_row_to_action_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list lead actions from Supabase.") from exc

    def list_pending_actions(self) -> list[LeadActionRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_actions")
                .select("*")
                .eq("status", ActionStatus.PENDING_APPROVAL.value)
                .order("created_at", desc=False)
                .execute()
            )
            return [_row_to_action_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list pending actions from Supabase.") from exc

    def list_all_actions(self) -> list[LeadActionRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_actions")
                .select("*")
                .order("created_at", desc=True)
                .execute()
            )
            return [_row_to_action_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list all actions from Supabase.") from exc

    def list_recent_events(self, limit: int = 25) -> list[LeadEventRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_events")
                .select("*")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            return [_row_to_event_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list recent events from Supabase.") from exc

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
        client = self._get_client()
        try:
            response = client.rpc(
                "transition_lead_action",
                {
                    "p_action_id": action_id,
                    "p_expected_from_status": expected_from_status.value,
                    "p_to_status": to_status.value,
                    "p_actor_id": actor_id,
                    "p_reason": reason,
                    "p_event_type": event_type,
                    "p_transition_metadata": transition_metadata or {},
                    "p_execution_result": execution_result,
                },
            ).execute()
            rows = response.data or []
            return _row_to_action_record(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to atomically transition lead action in Supabase.") from exc

    def list_action_transitions(self, action_id: str) -> list[ActionTransitionRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_action_transitions")
                .select("*")
                .eq("action_id", action_id)
                .order("created_at", desc=False)
                .execute()
            )
            return [_row_to_transition_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list action transitions from Supabase.") from exc

    def save_icp_profile(self, profile: ICPProfile) -> ICPProfile:
        client = self._get_client()
        payload = {
            "id": profile.profile_id,
            "profile_name": profile.profile_name,
            "target_industries": profile.target_industries,
            "company_size_ranges": [r.model_dump(mode="json") for r in profile.company_size_ranges],
            "minimum_budget": profile.minimum_budget,
            "preferred_budget": profile.preferred_budget,
            "target_geographies": profile.target_geographies,
            "target_requirements": profile.target_requirements,
            "scoring_preferences": profile.scoring_preferences.model_dump(mode="json"),
            "created_at": profile.created_at.isoformat(),
            "updated_at": profile.updated_at.isoformat(),
        }
        try:
            response = client.table("icp_profiles").insert(payload).execute()
            rows = response.data or []
            return _row_to_icp_profile(rows[0]) if rows else profile
        except Exception as exc:
            raise RepositoryError("Failed to persist ICP profile to Supabase.") from exc

    def get_icp_profile(self, profile_id: str) -> ICPProfile | None:
        client = self._get_client()
        try:
            response = (
                client.table("icp_profiles")
                .select("*")
                .eq("id", profile_id)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            return _row_to_icp_profile(rows[0]) if rows else None
        except Exception as exc:
            raise RepositoryError("Failed to retrieve ICP profile from Supabase.") from exc

    def list_icp_profiles(self) -> list[ICPProfile]:
        client = self._get_client()
        try:
            response = client.table("icp_profiles").select("*").execute()
            return [_row_to_icp_profile(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list ICP profiles from Supabase.") from exc

    def record_event(
        self,
        lead_id: str,
        event_type: str,
        event_data: dict[str, Any] | None = None,
    ) -> LeadEventRecord:
        client = self._get_client()
        event_id = str(uuid4())
        created_at = datetime.now(timezone.utc)
        payload = {
            "id": event_id,
            "lead_id": lead_id,
            "event_type": event_type,
            "event_data": event_data or {},
            "created_at": created_at.isoformat(),
        }
        try:
            response = client.table("lead_events").insert(payload).execute()
            rows = response.data or []
            if rows:
                return _row_to_event_record(rows[0])
            return LeadEventRecord(
                id=event_id,
                lead_id=lead_id,
                event_type=event_type,
                event_data=event_data or {},
                created_at=created_at,
            )
        except Exception as exc:
            raise RepositoryError("Failed to record lead event in Supabase.") from exc

    def list_events(self, lead_id: str) -> list[LeadEventRecord]:
        client = self._get_client()
        try:
            response = (
                client.table("lead_events")
                .select("*")
                .eq("lead_id", lead_id)
                .order("created_at", desc=False)
                .execute()
            )
            return [_row_to_event_record(row) for row in (response.data or [])]
        except Exception as exc:
            raise RepositoryError("Failed to list lead events from Supabase.") from exc

    def clear(self) -> None:
        raise RepositoryError(
            "clear() is not supported on SupabaseLeadRepository to prevent accidental data loss."
        )
