"""Pydantic schemas for Step 7 CRM Dashboard read-only endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.actions import ActionTransitionRecord, LeadActionRecord
from app.schemas.events import LeadEventRecord, StoredQualificationRecord
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.scoring import LeadClassification, StoredScoreRecord


class LeadSummaryItem(BaseModel):
    """Row item for the searchable, filterable Leads table."""

    lead_id: str
    name: str
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    source: LeadSource
    classification: LeadClassification | None = None
    score: int | None = None
    qualification_confidence: float | None = None
    review_required: bool = False
    latest_action_status: str | None = None
    created_at: datetime


class PaginatedLeadsResponse(BaseModel):
    """Paginated leads list response."""

    items: list[LeadSummaryItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 1


class ActionWithTransitions(BaseModel):
    """Action paired with its append-only transition history."""

    action: LeadActionRecord
    transitions: list[ActionTransitionRecord] = Field(default_factory=list)


class LeadDetailResponse(BaseModel):
    """Complete lead lifecycle view for /leads/:leadId."""

    lead: CanonicalLead
    qualifications: list[StoredQualificationRecord] = Field(default_factory=list)
    scores: list[StoredScoreRecord] = Field(default_factory=list)
    actions: list[ActionWithTransitions] = Field(default_factory=list)
    events: list[LeadEventRecord] = Field(default_factory=list)


class DashboardKPIs(BaseModel):
    total_leads: int = 0
    hot_leads: int = 0
    warm_leads: int = 0
    cold_leads: int = 0
    unscored_leads: int = 0
    pending_approvals: int = 0
    review_required_leads: int = 0


class TrendPoint(BaseModel):
    date: str
    count: int


class FunnelStage(BaseModel):
    stage: str
    count: int


class DashboardSummaryResponse(BaseModel):
    """Aggregate KPIs and chart datasets for /dashboard."""

    kpis: DashboardKPIs
    classification_distribution: dict[str, int]
    source_distribution: dict[str, int]
    intake_trend: list[TrendPoint] = Field(default_factory=list)
    funnel: list[FunnelStage] = Field(default_factory=list)


class ActivityFeedItem(BaseModel):
    id: str
    lead_id: str
    lead_name: str | None = None
    event_type: str
    event_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DashboardActivityResponse(BaseModel):
    """Recent activity feed for /dashboard."""

    items: list[ActivityFeedItem] = Field(default_factory=list)
    total: int = 0
