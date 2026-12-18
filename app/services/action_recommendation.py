"""Deterministic Action Recommendation Engine (Step 5)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.repositories.base import LeadRepository
from app.repositories.exceptions import DuplicateActionError
from app.schemas.actions import (
    ActionChannel,
    ActionPriority,
    ActionStatus,
    ActionType,
    LeadActionRecord,
    RecommendActionResponse,
)
from app.schemas.lead import CanonicalLead
from app.schemas.scoring import LeadClassification, StoredScoreRecord

ACTION_ROUTING_RULE_VERSION = "action-routing-v1.0.0"


class InvalidScoreForRoutingError(ValueError):
    """Raised when a score record is invalid or inconsistent for routing."""


class ActionRecommendationService:
    """Deterministic routing engine: converts a StoredScoreRecord into a PENDING_APPROVAL action.

    Never uses an LLM, never bypasses review_required, and enforces idempotency
    per (lead_id, score_id, rule_version).
    """

    def __init__(
        self,
        repository: LeadRepository,
        rule_version: str = ACTION_ROUTING_RULE_VERSION,
    ) -> None:
        self._repository = repository
        self._rule_version = rule_version

    def recommend(
        self,
        lead: CanonicalLead,
        score: StoredScoreRecord,
        *,
        actor_id: str | None = None,
    ) -> RecommendActionResponse:
        """Deterministically evaluate routing rules and persist a PENDING_APPROVAL action."""
        self._validate_score_consistency(lead, score)

        idempotency_key = f"recommend:{lead.lead_id}:{score.id}:{self._rule_version}"
        existing = self._repository.get_action_by_idempotency_key(idempotency_key)
        if existing is not None:
            return RecommendActionResponse(action=existing, idempotent_replay=True)

        action_type, priority, channel, reason = self._evaluate_rules(score)
        now = datetime.now(timezone.utc)

        action = LeadActionRecord(
            id=str(uuid4()),
            lead_id=lead.lead_id,
            score_id=score.id,
            action_type=action_type,
            recommended_channel=channel,
            priority=priority,
            status=ActionStatus.PENDING_APPROVAL,
            recommendation_reason=reason,
            action_payload={
                "classification": score.classification.value,
                "score": score.score,
                "review_required": score.review_required,
                "review_reasons": score.review_reasons,
                "qualification_confidence": score.qualification_confidence,
            },
            approval_required=True,
            idempotency_key=idempotency_key,
            rule_version=self._rule_version,
            created_at=now,
            updated_at=now,
        )

        try:
            created = self._repository.create_action(action, actor_id=actor_id)
            return RecommendActionResponse(action=created, idempotent_replay=False)
        except DuplicateActionError:
            existing = self._repository.get_action_by_idempotency_key(idempotency_key)
            if existing is not None:
                return RecommendActionResponse(action=existing, idempotent_replay=True)
            raise

    def _validate_score_consistency(
        self,
        lead: CanonicalLead,
        score: StoredScoreRecord,
    ) -> None:
        if score.lead_id != lead.lead_id:
            raise InvalidScoreForRoutingError("Score record does not belong to the requested lead.")
        if score.score != score.buying_readiness_score + score.business_fit_score:
            raise InvalidScoreForRoutingError(
                "Score record is inconsistent: score != buying_readiness_score + business_fit_score."
            )

    def _evaluate_rules(
        self,
        score: StoredScoreRecord,
    ) -> tuple[ActionType, ActionPriority, ActionChannel, str]:
        # Guardrail: review_required ALWAYS routes to HUMAN_REVIEW regardless of classification
        if score.review_required:
            priority = (
                ActionPriority.HIGH
                if score.classification == LeadClassification.HOT
                else ActionPriority.MEDIUM
                if score.classification == LeadClassification.WARM
                else ActionPriority.LOW
            )
            reasons = "; ".join(score.review_reasons) or "Guardrail flagged review_required=True."
            return (
                ActionType.HUMAN_REVIEW,
                priority,
                ActionChannel.MANUAL,
                f"Lead classified as {score.classification.value} ({score.score}/100) with "
                f"review_required=True ({reasons}). Held for human review.",
            )

        if score.classification == LeadClassification.HOT:
            return (
                ActionType.PRIORITY_FOLLOW_UP,
                ActionPriority.HIGH,
                ActionChannel.CRM,
                f"HOT lead ({score.score}/100) with review_required=False; "
                "recommended for priority sales follow-up.",
            )

        if score.classification == LeadClassification.WARM:
            return (
                ActionType.NURTURE_FOLLOW_UP,
                ActionPriority.MEDIUM,
                ActionChannel.EMAIL,
                f"WARM lead ({score.score}/100) with review_required=False; "
                "recommended for nurture email draft follow-up.",
            )

        return (
            ActionType.LOW_PRIORITY_NURTURE,
            ActionPriority.LOW,
            ActionChannel.MANUAL,
            f"COLD lead ({score.score}/100) with review_required=False; "
            "recommended for low-priority nurture queue.",
        )
