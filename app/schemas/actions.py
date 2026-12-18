"""Pydantic schemas for Step 5: Action & Routing Automation."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ActionType(str, Enum):
    """Deterministic recommended action types."""

    PRIORITY_FOLLOW_UP = "PRIORITY_FOLLOW_UP"
    NURTURE_FOLLOW_UP = "NURTURE_FOLLOW_UP"
    LOW_PRIORITY_NURTURE = "LOW_PRIORITY_NURTURE"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class ActionChannel(str, Enum):
    """Supported execution channels."""

    EMAIL = "email"
    CRM = "crm"
    MANUAL = "manual"
    NONE = "none"


class ActionPriority(str, Enum):
    """Action urgency/priority levels."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ActionStatus(str, Enum):
    """Strict action lifecycle states."""

    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTING = "EXECUTING"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    EXECUTION_UNKNOWN = "EXECUTION_UNKNOWN"
    CANCELLED = "CANCELLED"


ALLOWED_TRANSITIONS: dict[ActionStatus, set[ActionStatus]] = {
    ActionStatus.PENDING_APPROVAL: {
        ActionStatus.APPROVED,
        ActionStatus.REJECTED,
        ActionStatus.CANCELLED,
    },
    ActionStatus.APPROVED: {
        ActionStatus.EXECUTING,
        ActionStatus.CANCELLED,
    },
    ActionStatus.EXECUTING: {
        ActionStatus.EXECUTED,
        ActionStatus.FAILED,
        ActionStatus.EXECUTION_UNKNOWN,
    },
    ActionStatus.REJECTED: set(),
    ActionStatus.EXECUTED: set(),
    ActionStatus.FAILED: set(),
    ActionStatus.EXECUTION_UNKNOWN: set(),
    ActionStatus.CANCELLED: set(),
}


class AdapterExecutionResult(BaseModel):
    """Structured result returned by all execution adapters."""

    adapter_name: str = Field(..., min_length=1)
    status: Literal["executed", "failed", "unknown"]
    execution_reference: str = Field(..., min_length=1)
    timestamp: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class ActionTransitionRecord(BaseModel):
    """Append-only state transition record from lead_action_transitions."""

    id: str
    action_id: str
    from_status: ActionStatus | None = None
    to_status: ActionStatus
    actor_id: str | None = None
    reason: str | None = None
    transition_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class LeadActionRecord(BaseModel):
    """Persisted action record from lead_actions."""

    id: str
    lead_id: str
    score_id: str
    action_type: ActionType
    recommended_channel: ActionChannel = ActionChannel.MANUAL
    priority: ActionPriority
    status: ActionStatus
    recommendation_reason: str
    action_payload: dict[str, Any] = Field(default_factory=dict)
    approval_required: bool = True
    approved_by: str | None = None
    approved_at: datetime | None = None
    rejected_by: str | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    execution_result: dict[str, Any] | None = None
    idempotency_key: str
    rule_version: str
    created_at: datetime
    updated_at: datetime


class RecommendActionResponse(BaseModel):
    """Response for POST /api/v1/leads/{lead_id}/recommend-action."""

    action: LeadActionRecord
    idempotent_replay: bool = False


class ActionDetailResponse(BaseModel):
    """Response for GET /api/v1/actions/{action_id}."""

    action: LeadActionRecord
    transitions: list[ActionTransitionRecord] = Field(default_factory=list)


class ActionListResponse(BaseModel):
    """Response for listing actions."""

    actions: list[LeadActionRecord] = Field(default_factory=list)
    total: int = 0


class ApproveActionRequest(BaseModel):
    """Optional request body for POST /api/v1/actions/{action_id}/approve."""

    reason: str | None = Field(default=None, max_length=500)


class RejectActionRequest(BaseModel):
    """Request body for POST /api/v1/actions/{action_id}/reject."""

    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Rejection reason must be at least 3 non-whitespace characters.")
        return cleaned


class ExecuteActionResponse(BaseModel):
    """Response for POST /api/v1/actions/{action_id}/execute."""

    action: LeadActionRecord
    execution_result: AdapterExecutionResult | None = None
