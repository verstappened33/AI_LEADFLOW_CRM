"""Read-only CRM Dashboard & Lead Management API endpoints (Step 7)."""

from __future__ import annotations

import math
from collections import Counter
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import get_lead_repository
from app.repositories.base import LeadRepository
from app.schemas.actions import ActionListResponse, ActionStatus
from app.schemas.dashboard import (
    ActionWithTransitions,
    ActivityFeedItem,
    DashboardActivityResponse,
    DashboardKPIs,
    DashboardSummaryResponse,
    FunnelStage,
    LeadDetailResponse,
    LeadSummaryItem,
    PaginatedLeadsResponse,
    TrendPoint,
)
from app.schemas.lead import LeadSource
from app.schemas.scoring import LeadClassification

router = APIRouter(prefix="/api/v1", tags=["Dashboard"])


@router.get(
    "/leads",
    response_model=PaginatedLeadsResponse,
    summary="List, search, filter, sort, and paginate leads",
)
def list_leads(
    q: str | None = Query(default=None, description="Search by name, email, company, or phone."),
    classification: LeadClassification | None = Query(default=None),
    source: LeadSource | None = Query(default=None),
    review_required: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_by: Literal["created_at", "score", "name"] = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    repository: LeadRepository = Depends(get_lead_repository),
) -> PaginatedLeadsResponse:
    leads = repository.list_all()
    summaries: list[LeadSummaryItem] = []

    query_lower = q.strip().lower() if q and q.strip() else None

    for lead in leads:
        if source is not None and lead.source != source:
            continue
        if date_from is not None and lead.created_at < date_from:
            continue
        if date_to is not None and lead.created_at > date_to:
            continue
        if query_lower is not None:
            haystack = " ".join(
                filter(None, [lead.name, lead.email, lead.company, lead.phone])
            ).lower()
            if query_lower not in haystack:
                continue

        latest_score = repository.get_latest_score(lead.lead_id)
        lead_cls = latest_score.classification if latest_score else None
        lead_rev = latest_score.review_required if latest_score else False

        if classification is not None and lead_cls != classification:
            continue
        if review_required is not None and lead_rev != review_required:
            continue

        actions = repository.list_actions_for_lead(lead.lead_id)
        latest_action_status = actions[0].status.value if actions else None

        summaries.append(
            LeadSummaryItem(
                lead_id=lead.lead_id,
                name=lead.name,
                email=lead.email,
                phone=lead.phone,
                company=lead.company,
                source=lead.source,
                classification=lead_cls,
                score=latest_score.score if latest_score else None,
                qualification_confidence=(
                    latest_score.qualification_confidence if latest_score else None
                ),
                review_required=lead_rev,
                latest_action_status=latest_action_status,
                created_at=lead.created_at,
            )
        )

    reverse = sort_dir == "desc"
    if sort_by == "score":
        summaries.sort(key=lambda x: (x.score is not None, x.score or -1), reverse=reverse)
    elif sort_by == "name":
        summaries.sort(key=lambda x: x.name.lower(), reverse=reverse)
    else:
        summaries.sort(key=lambda x: x.created_at, reverse=reverse)

    total = len(summaries)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    page_items = summaries[start : start + page_size]

    return PaginatedLeadsResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/leads/{lead_id}",
    response_model=LeadDetailResponse,
    summary="Retrieve full lead lifecycle (lead, qualifications, scores, actions, events)",
)
def get_lead_detail(
    lead_id: str,
    repository: LeadRepository = Depends(get_lead_repository),
) -> LeadDetailResponse:
    lead = repository.get_by_id(lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "lead_not_found", "message": f"Lead '{lead_id}' was not found."},
        )

    qualifications = repository.list_qualifications(lead_id)
    scores = repository.list_scores(lead_id)
    actions = [
        ActionWithTransitions(
            action=act,
            transitions=repository.list_action_transitions(act.id),
        )
        for act in repository.list_actions_for_lead(lead_id)
    ]
    events = repository.list_events(lead_id)

    return LeadDetailResponse(
        lead=lead,
        qualifications=qualifications,
        scores=scores,
        actions=actions,
        events=events,
    )


@router.get(
    "/dashboard/summary",
    response_model=DashboardSummaryResponse,
    summary="Aggregate CRM dashboard KPIs, distributions, trend, and funnel",
)
def get_dashboard_summary(
    repository: LeadRepository = Depends(get_lead_repository),
) -> DashboardSummaryResponse:
    leads = repository.list_all()
    all_actions = repository.list_all_actions()

    cls_counts: Counter[str] = Counter({"HOT": 0, "WARM": 0, "COLD": 0, "UNSCORED": 0})
    src_counts: Counter[str] = Counter({"instagram": 0, "website": 0})
    day_counts: Counter[str] = Counter()

    qualified_leads = 0
    scored_leads = 0
    review_required_leads = 0

    for lead in leads:
        src_counts[lead.source.value] += 1
        day_counts[lead.created_at.strftime("%Y-%m-%d")] += 1

        if repository.get_latest_successful_qualification(lead.lead_id) is not None:
            qualified_leads += 1

        latest_score = repository.get_latest_score(lead.lead_id)
        if latest_score is not None:
            scored_leads += 1
            cls_counts[latest_score.classification.value] += 1
            if latest_score.review_required:
                review_required_leads += 1
        else:
            cls_counts["UNSCORED"] += 1

    pending_approvals = sum(
        1 for a in all_actions if a.status == ActionStatus.PENDING_APPROVAL
    )
    executed_actions = sum(1 for a in all_actions if a.status == ActionStatus.EXECUTED)

    trend = [TrendPoint(date=d, count=c) for d, c in sorted(day_counts.items())]
    funnel = [
        FunnelStage(stage="Captured", count=len(leads)),
        FunnelStage(stage="Qualified", count=qualified_leads),
        FunnelStage(stage="Scored", count=scored_leads),
        FunnelStage(stage="Actions Recommended", count=len(all_actions)),
        FunnelStage(stage="Actions Executed", count=executed_actions),
    ]

    return DashboardSummaryResponse(
        kpis=DashboardKPIs(
            total_leads=len(leads),
            hot_leads=cls_counts["HOT"],
            warm_leads=cls_counts["WARM"],
            cold_leads=cls_counts["COLD"],
            unscored_leads=cls_counts["UNSCORED"],
            pending_approvals=pending_approvals,
            review_required_leads=review_required_leads,
        ),
        classification_distribution=dict(cls_counts),
        source_distribution=dict(src_counts),
        intake_trend=trend,
        funnel=funnel,
    )


@router.get(
    "/dashboard/activity",
    response_model=DashboardActivityResponse,
    summary="Recent CRM activity feed across leads, qualifications, scores, and actions",
)
def get_dashboard_activity(
    limit: int = Query(default=20, ge=1, le=100),
    repository: LeadRepository = Depends(get_lead_repository),
) -> DashboardActivityResponse:
    events = repository.list_recent_events(limit=limit)
    lead_name_cache: dict[str, str | None] = {}
    items: list[ActivityFeedItem] = []

    for ev in events:
        if ev.lead_id not in lead_name_cache:
            lead = repository.get_by_id(ev.lead_id)
            lead_name_cache[ev.lead_id] = lead.name if lead else None
        items.append(
            ActivityFeedItem(
                id=ev.id,
                lead_id=ev.lead_id,
                lead_name=lead_name_cache[ev.lead_id],
                event_type=ev.event_type,
                event_data=ev.event_data,
                created_at=ev.created_at,
            )
        )

    return DashboardActivityResponse(items=items, total=len(items))


@router.get(
    "/actions",
    response_model=ActionListResponse,
    summary="List all actions (optionally filtered by status) for Action Centre history",
)
def list_all_actions(
    action_status: ActionStatus | None = Query(default=None, alias="status"),
    repository: LeadRepository = Depends(get_lead_repository),
) -> ActionListResponse:
    actions = repository.list_all_actions()
    if action_status is not None:
        actions = [a for a in actions if a.status == action_status]
    return ActionListResponse(actions=actions, total=len(actions))
