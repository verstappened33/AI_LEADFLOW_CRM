"""Action & Routing API endpoints (Step 5)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.api.auth import get_current_actor
from app.api.dependencies import (
    get_action_approval_service,
    get_action_execution_service,
    get_action_recommendation_service,
    get_lead_repository,
)
from app.repositories.base import LeadRepository
from app.schemas.actions import (
    ActionDetailResponse,
    ActionListResponse,
    ApproveActionRequest,
    ExecuteActionResponse,
    LeadActionRecord,
    RecommendActionResponse,
    RejectActionRequest,
)
from app.services.action_approval import (
    ActionApprovalService,
    ActionNotFoundError,
    InvalidActionTransitionError,
)
from app.services.action_execution import ActionExecutionService
from app.services.action_recommendation import (
    ActionRecommendationService,
    InvalidScoreForRoutingError,
)

router = APIRouter(prefix="/api/v1", tags=["Actions"])


@router.post(
    "/leads/{lead_id}/recommend-action",
    response_model=RecommendActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a deterministic action recommendation from the latest lead score",
)
def recommend_action(
    lead_id: str,
    repository: LeadRepository = Depends(get_lead_repository),
    service: ActionRecommendationService = Depends(get_action_recommendation_service),
    actor_id: str = Depends(get_current_actor),
) -> RecommendActionResponse:
    lead = repository.get_by_id(lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "lead_not_found", "message": f"Lead '{lead_id}' was not found."},
        )

    score = repository.get_latest_score(lead_id)
    if score is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "score_not_found",
                "message": (
                    f"Lead '{lead_id}' has no scoring record yet. "
                    "Run POST /api/v1/leads/{lead_id}/score first."
                ),
            },
        )

    try:
        return service.recommend(lead, score, actor_id=actor_id)
    except InvalidScoreForRoutingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "invalid_score", "message": str(exc)},
        ) from exc


@router.get(
    "/leads/{lead_id}/actions",
    response_model=ActionListResponse,
    summary="List all recommended actions for a lead",
)
def list_lead_actions(
    lead_id: str,
    repository: LeadRepository = Depends(get_lead_repository),
) -> ActionListResponse:
    lead = repository.get_by_id(lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "lead_not_found", "message": f"Lead '{lead_id}' was not found."},
        )
    actions = repository.list_actions_for_lead(lead_id)
    return ActionListResponse(actions=actions, total=len(actions))


@router.get(
    "/actions/pending",
    response_model=ActionListResponse,
    summary="List all actions awaiting human approval",
)
def list_pending_actions(
    repository: LeadRepository = Depends(get_lead_repository),
) -> ActionListResponse:
    actions = repository.list_pending_actions()
    return ActionListResponse(actions=actions, total=len(actions))


@router.get(
    "/actions/{action_id}",
    response_model=ActionDetailResponse,
    summary="Retrieve action details and append-only transition history",
)
def get_action_detail(
    action_id: str,
    repository: LeadRepository = Depends(get_lead_repository),
) -> ActionDetailResponse:
    action = repository.get_action(action_id)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "action_not_found", "message": f"Action '{action_id}' was not found."},
        )
    transitions = repository.list_action_transitions(action_id)
    return ActionDetailResponse(action=action, transitions=transitions)


@router.post(
    "/actions/{action_id}/approve",
    response_model=LeadActionRecord,
    summary="Approve a PENDING_APPROVAL action",
)
def approve_action(
    action_id: str,
    request: ApproveActionRequest | None = Body(default=None),
    service: ActionApprovalService = Depends(get_action_approval_service),
    actor_id: str = Depends(get_current_actor),
) -> LeadActionRecord:
    try:
        return service.approve(
            action_id,
            actor_id=actor_id,
            reason=request.reason if request else None,
        )
    except ActionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "action_not_found", "message": str(exc)},
        ) from exc
    except InvalidActionTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "invalid_action_transition", "message": str(exc)},
        ) from exc


@router.post(
    "/actions/{action_id}/reject",
    response_model=LeadActionRecord,
    summary="Reject a PENDING_APPROVAL action with a mandatory reason",
)
def reject_action(
    action_id: str,
    request: RejectActionRequest,
    service: ActionApprovalService = Depends(get_action_approval_service),
    actor_id: str = Depends(get_current_actor),
) -> LeadActionRecord:
    try:
        return service.reject(
            action_id,
            actor_id=actor_id,
            reason=request.reason,
        )
    except ActionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "action_not_found", "message": str(exc)},
        ) from exc
    except InvalidActionTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "invalid_action_transition", "message": str(exc)},
        ) from exc


@router.post(
    "/actions/{action_id}/execute",
    response_model=ExecuteActionResponse,
    summary="Atomically claim and execute an APPROVED action through its adapter",
)
def execute_action(
    action_id: str,
    service: ActionExecutionService = Depends(get_action_execution_service),
    actor_id: str = Depends(get_current_actor),
) -> ExecuteActionResponse:
    try:
        return service.execute(action_id, actor_id=actor_id)
    except ActionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "action_not_found", "message": str(exc)},
        ) from exc
    except InvalidActionTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "invalid_action_transition", "message": str(exc)},
        ) from exc
