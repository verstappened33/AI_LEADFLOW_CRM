"""Lead intake API endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status

from app.api.dependencies import (
    get_lead_intake_service,
    get_lead_qualification_service,
    get_lead_repository,
    get_lead_scoring_service,
)
from app.llm.exceptions import (
    LLMConfigurationError,
    LLMMalformedOutputError,
    LLMProviderError,
    LLMTimeoutError,
)
from app.repositories.base import LeadRepository
from app.schemas.instagram import InstagramLeadInput
from app.schemas.lead import LeadIntakeResponse
from app.schemas.qualification import LeadQualificationResponse
from app.schemas.scoring import ICPProfile, LeadScoreRequest, LeadScoreResponse
from app.schemas.website import WebsiteLeadInput
from app.services.lead_intake import LeadIntakeService
from app.services.qualification import LeadQualificationService
from app.services.scoring import LeadScoringService

router = APIRouter(prefix="/api/v1/leads", tags=["Leads"])


@router.post(
    "/instagram",
    response_model=LeadIntakeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a simulated Instagram lead",
    description=(
        "Accepts a simulated Instagram webhook-style JSON payload, normalizes it "
        "into the canonical lead schema, checks for exact duplicates (source + external_lead_id), "
        "and flags possible matches on normalized email or phone without auto-merging."
    ),
    responses={
        200: {"description": "Exact duplicate detected; existing canonical lead returned."},
        201: {"description": "Lead normalized and stored (with or without possible matches)."},
        422: {"description": "Validation error on incoming payload."},
    },
)
def ingest_instagram_lead(
    payload: InstagramLeadInput,
    response: Response,
    service: LeadIntakeService = Depends(get_lead_intake_service),
) -> LeadIntakeResponse:
    """Normalize and store a simulated Instagram lead."""
    result = service.ingest_instagram(payload)
    if result.is_duplicate:
        response.status_code = status.HTTP_200_OK
    return result


@router.post(
    "/website",
    response_model=LeadIntakeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a website form lead",
    description=(
        "Accepts a website form JSON payload, normalizes it into the canonical lead schema, "
        "checks for exact duplicates (source + submission_id), and flags possible matches "
        "on normalized email or phone without auto-merging."
    ),
    responses={
        200: {"description": "Exact duplicate detected; existing canonical lead returned."},
        201: {"description": "Lead normalized and stored (with or without possible matches)."},
        422: {"description": "Validation error on incoming payload."},
    },
)
def ingest_website_lead(
    payload: WebsiteLeadInput,
    response: Response,
    service: LeadIntakeService = Depends(get_lead_intake_service),
) -> LeadIntakeResponse:
    """Normalize and store a website form lead."""
    result = service.ingest_website(payload)
    if result.is_duplicate:
        response.status_code = status.HTTP_200_OK
    return result


@router.post(
    "/{lead_id}/qualify",
    response_model=LeadQualificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Qualify a stored canonical lead using AI",
    description=(
        "Retrieves a canonical lead from the repository by lead_id and uses the "
        "configured LLM provider to extract structured qualification attributes "
        "with evidence verification. Does not mutate the original lead."
    ),
    responses={
        200: {"description": "Lead qualified successfully."},
        404: {"description": "Lead not found in repository."},
        502: {"description": "LLM provider failure, malformed output, or unverified evidence."},
        503: {"description": "LLM provider is not configured (e.g., missing API key)."},
        504: {"description": "LLM provider request timed out."},
    },
)
def qualify_lead(
    lead_id: str,
    repository: LeadRepository = Depends(get_lead_repository),
    qualification_service: LeadQualificationService = Depends(get_lead_qualification_service),
) -> LeadQualificationResponse:
    """Qualify an existing canonical lead by ID."""
    lead = repository.get_by_id(lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "lead_not_found",
                "message": f"Lead '{lead_id}' was not found.",
            },
        )

    try:
        qualification = qualification_service.qualify(lead)
    except LLMTimeoutError as exc:
        _record_qualification_failure_event(repository, lead.lead_id, "llm_timeout", str(exc))
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "error": "llm_timeout",
                "qualification_status": "failed",
                "message": str(exc),
            },
        ) from exc
    except LLMConfigurationError as exc:
        _record_qualification_failure_event(
            repository, lead.lead_id, "llm_not_configured", str(exc)
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "llm_not_configured",
                "qualification_status": "failed",
                "message": str(exc),
            },
        ) from exc
    except LLMMalformedOutputError as exc:
        _record_qualification_failure_event(
            repository, lead.lead_id, "llm_malformed_output", str(exc)
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "error": "llm_malformed_output",
                "qualification_status": "failed",
                "message": str(exc),
            },
        ) from exc
    except LLMProviderError as exc:
        _record_qualification_failure_event(
            repository, lead.lead_id, "llm_provider_error", str(exc)
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "error": "llm_provider_error",
                "qualification_status": "failed",
                "message": str(exc),
            },
        ) from exc

    stored = repository.save_qualification(lead.lead_id, qualification)
    repository.record_event(
        lead_id=lead.lead_id,
        event_type="lead_qualified",
        event_data={
            "qualification_id": stored.id,
            "prompt_version": qualification.prompt_version,
            "intent": qualification.intent.value,
            "qualification_status": qualification.qualification_status,
        },
    )

    return LeadQualificationResponse(
        lead_id=lead.lead_id,
        qualification=qualification,
    )


def _record_qualification_failure_event(
    repository: LeadRepository,
    lead_id: str,
    error_code: str,
    reason: str,
) -> None:
    """Best-effort audit log for failed qualification attempts."""
    try:
        repository.record_event(
            lead_id=lead_id,
            event_type="lead_qualification_failed",
            event_data={"error": error_code, "reason": reason},
        )
    except Exception:
        # Never mask the primary qualification error if audit logging fails
        pass


@router.post(
    "/{lead_id}/score",
    response_model=LeadScoreResponse,
    status_code=status.HTTP_200_OK,
    summary="Score and classify a qualified lead deterministically",
    description=(
        "Retrieves a stored canonical lead and its latest successful AI qualification, "
        "applies the deterministic 100-point scoring engine (with optional ICP profile), "
        "evaluates human-review guardrails, persists the score history, and logs audit events."
    ),
    responses={
        200: {"description": "Lead scored and persisted successfully."},
        404: {"description": "Lead or requested ICP profile not found."},
        409: {"description": "Lead has no successful qualification yet."},
        422: {"description": "Invalid scoring request or ICP profile."},
        503: {"description": "Database unavailable."},
    },
)
def score_lead(
    lead_id: str,
    request: LeadScoreRequest | None = Body(default=None),
    repository: LeadRepository = Depends(get_lead_repository),
    scoring_service: LeadScoringService = Depends(get_lead_scoring_service),
) -> LeadScoreResponse:
    """Deterministically score and classify an already-qualified lead."""
    lead = repository.get_by_id(lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "lead_not_found",
                "message": f"Lead '{lead_id}' was not found.",
            },
        )

    qualification = repository.get_latest_successful_qualification(lead_id)
    if qualification is None:
        _record_scoring_failure_event(
            repository,
            lead_id,
            "qualification_not_found",
            "No successful qualification found for lead.",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "qualification_not_found",
                "message": (
                    f"Lead '{lead_id}' does not have a successful qualification yet. "
                    "Run POST /api/v1/leads/{lead_id}/qualify first."
                ),
            },
        )

    icp_profile: ICPProfile | None = None
    if request is not None:
        if request.icp_profile is not None:
            icp_profile = request.icp_profile
        elif request.icp_profile_id:
            icp_profile = repository.get_icp_profile(request.icp_profile_id)
            if icp_profile is None:
                _record_scoring_failure_event(
                    repository,
                    lead_id,
                    "icp_profile_not_found",
                    f"ICP profile '{request.icp_profile_id}' was not found.",
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "icp_profile_not_found",
                        "message": f"ICP profile '{request.icp_profile_id}' was not found.",
                    },
                )

    scoring = scoring_service.score(
        lead=lead,
        qualification=qualification,
        icp_profile=icp_profile,
    )
    stored = repository.save_score(scoring)

    repository.record_event(
        lead_id=lead_id,
        event_type="lead_scored",
        event_data={
            "score_id": stored.id,
            "score": scoring.score,
            "classification": scoring.classification.value,
            "buying_readiness_score": scoring.buying_readiness_score,
            "business_fit_score": scoring.business_fit_score,
            "icp_profile_id": scoring.icp_profile_id,
            "scoring_version": scoring.scoring_version,
            "review_required": scoring.review_required,
        },
    )

    if scoring.review_required:
        repository.record_event(
            lead_id=lead_id,
            event_type="human_review_required",
            event_data={
                "score_id": stored.id,
                "score": scoring.score,
                "classification": scoring.classification.value,
                "qualification_confidence": scoring.qualification_confidence,
                "review_reasons": scoring.review_reasons,
                "scoring_version": scoring.scoring_version,
            },
        )

    return LeadScoreResponse(
        score_id=stored.id,
        scoring=scoring,
        metadata={
            "qualification_id": qualification.id,
            "business_fit_mode": "configured_icp" if icp_profile is not None else "unconfigured_neutral",
        },
    )


def _record_scoring_failure_event(
    repository: LeadRepository,
    lead_id: str,
    error_code: str,
    reason: str,
) -> None:
    """Best-effort audit log for failed scoring attempts."""
    try:
        repository.record_event(
            lead_id=lead_id,
            event_type="lead_scoring_failed",
            event_data={"error": error_code, "reason": reason},
        )
    except Exception:
        pass
