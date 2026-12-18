"""Dependency injection providers for FastAPI routes."""

from __future__ import annotations

import os

from app.llm.base import LLMProvider
from app.llm.gemini import GeminiLLMProvider
from app.prompts.qualification import QUALIFICATION_PROMPT_V1_1_0
from app.repositories.base import LeadRepository
from app.repositories.exceptions import RepositoryConfigurationError
from app.repositories.memory import InMemoryLeadRepository
from app.repositories.supabase import SupabaseLeadRepository
from app.services.action_approval import ActionApprovalService
from app.services.action_execution import ActionExecutionService
from app.services.action_recommendation import ActionRecommendationService
from app.services.lead_intake import LeadIntakeService
from app.services.normalizer import LeadNormalizer
from app.services.qualification import LeadQualificationService
from app.services.scoring import LeadScoringService

_default_memory_repository = InMemoryLeadRepository()
_default_normalizer = LeadNormalizer()


def get_lead_repository() -> LeadRepository:
    """Return the configured LeadRepository.

    Uses SupabaseLeadRepository by default (REPOSITORY_BACKEND=supabase).
    Set REPOSITORY_BACKEND=memory explicitly for local dev without Supabase.
    Never silently falls back to in-memory storage if Supabase is misconfigured.
    """
    backend = os.getenv("REPOSITORY_BACKEND", "supabase").strip().lower()
    if backend == "supabase":
        return SupabaseLeadRepository()
    if backend == "memory":
        return _default_memory_repository
    raise RepositoryConfigurationError(
        f"Unsupported REPOSITORY_BACKEND '{backend}'. Expected 'supabase' or 'memory'."
    )


def get_lead_normalizer() -> LeadNormalizer:
    """Return the LeadNormalizer instance."""
    return _default_normalizer


def get_lead_intake_service() -> LeadIntakeService:
    """Build a LeadIntakeService wired to the active repository and normalizer."""
    return LeadIntakeService(
        repository=get_lead_repository(),
        normalizer=get_lead_normalizer(),
    )


def get_llm_provider() -> LLMProvider:
    """Return the configured LLMProvider (Gemini via google-genai SDK by default)."""
    return GeminiLLMProvider()


def get_lead_qualification_service() -> LeadQualificationService:
    """Build a LeadQualificationService wired to the active LLMProvider and prompt version."""
    prompt_version = os.getenv("QUALIFICATION_PROMPT_VERSION", QUALIFICATION_PROMPT_V1_1_0).strip()
    return LeadQualificationService(
        llm_provider=get_llm_provider(),
        prompt_version=prompt_version or QUALIFICATION_PROMPT_V1_1_0,
    )


def get_lead_scoring_service() -> LeadScoringService:
    """Return the deterministic LeadScoringService."""
    return LeadScoringService()


def get_action_recommendation_service() -> ActionRecommendationService:
    """Build an ActionRecommendationService wired to the active repository."""
    return ActionRecommendationService(repository=get_lead_repository())


def get_action_approval_service() -> ActionApprovalService:
    """Build an ActionApprovalService wired to the active repository."""
    return ActionApprovalService(repository=get_lead_repository())


def get_action_execution_service() -> ActionExecutionService:
    """Build an ActionExecutionService wired to the active repository."""
    return ActionExecutionService(repository=get_lead_repository())
