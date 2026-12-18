"""Qualification runner supporting both live Gemini API and deterministic offline evaluation."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.gemini import GeminiLLMProvider
from app.prompts.qualification import QUALIFICATION_PROMPT_VERSION
from app.schemas.lead import CanonicalLead
from app.schemas.qualification import LeadQualificationResult
from app.services.qualification import (
    EvidenceVerificationError,
    LeadQualificationService,
)
from eval.schemas.evaluation import GroundTruthRecord

SUPPORTED_PROMPT_VERSIONS: dict[str, str] = {
    QUALIFICATION_PROMPT_VERSION: "Baseline Step 2 qualification prompt",
    "lead-qualification-v1.1.0-strict": "Strict anti-hallucination variant (configurable for A/B runs)",
}


class DeterministicOfflineLLMProvider(LLMProvider):
    """Deterministic offline provider for reproducible CI/local evaluation without paid API calls.

    Uses the ground-truth structured fields paired with verbatim quotes sliced from
    the original lead message so the real LeadQualificationService (JSON parsing,
    Pydantic validation, and evidence verification) and LeadScoringService are
    exercised end-to-end.
    """

    def __init__(self, truth_by_lead_id: dict[str, GroundTruthRecord]) -> None:
        self._truth_by_lead_id = truth_by_lead_id
        self._current_lead: CanonicalLead | None = None

    def set_current_lead(self, lead: CanonicalLead) -> None:
        self._current_lead = lead

    def generate_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
    ) -> str:
        assert self._current_lead is not None
        lead = self._current_lead
        truth = self._truth_by_lead_id[lead.lead_id]
        gt = truth.qualification

        msg = (lead.message or "").strip()
        quote = msg[: min(len(msg), 60)].strip() if msg else ""
        evidence = [{"field": "intent", "quote": quote}] if quote else []

        timeline = (
            {
                "raw_text": gt.timeline_category,
                "timeframe_category": gt.timeline_category,
                "target_date": None,
            }
            if gt.timeline_category != "unknown"
            else None
        )

        # Conservative confidence on contradictory/ambiguous cases so guardrails are exercised
        confidence = 0.45 if truth.expected_review_required else 0.90
        reqs = ["automated lead workflow"] if gt.intent.value in ("high", "medium") else []
        pains = ["manual lead triage"] if gt.intent.value == "high" else []

        payload: dict[str, Any] = {
            "intent": gt.intent.value,
            "budget": gt.budget,
            "currency": gt.currency,
            "timeline": timeline,
            "urgency": gt.urgency.value,
            "company_size": gt.company_size,
            "industry": gt.industry,
            "requirements": reqs,
            "decision_maker_likelihood": gt.decision_maker_likelihood.value,
            "pain_points": pains,
            "missing_information": gt.expected_missing_information,
            "confidence": confidence,
            "evidence": evidence,
            "reasoning": f"Offline deterministic extraction for scenario '{truth.scenario_category}'.",
        }
        return json.dumps(payload)


def run_qualification_for_lead(
    *,
    lead: CanonicalLead,
    service: LeadQualificationService,
    offline_provider: DeterministicOfflineLLMProvider | None = None,
) -> tuple[LeadQualificationResult | None, bool, str | None, float]:
    """Run LeadQualificationService on one lead, returning (result, evidence_ok, error, latency_ms).

    Never silently replaces failed live Gemini responses with mocked results.
    """
    if offline_provider is not None:
        offline_provider.set_current_lead(lead)

    start = time.perf_counter()
    try:
        result = service.qualify(lead)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return result, True, None, latency_ms
    except EvidenceVerificationError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return None, False, str(exc), latency_ms
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return None, True, f"{type(exc).__name__}: {exc}", latency_ms


def build_qualification_service(
    *,
    mode: str,
    model_id: str,
    prompt_version: str,
    truth_by_lead_id: dict[str, GroundTruthRecord],
) -> tuple[LeadQualificationService, DeterministicOfflineLLMProvider | None]:
    """Construct the real LeadQualificationService wired to either offline or live Gemini provider."""
    if mode == "offline":
        offline = DeterministicOfflineLLMProvider(truth_by_lead_id)
        return LeadQualificationService(llm_provider=offline, prompt_version=prompt_version), offline

    if mode == "live":
        provider = GeminiLLMProvider(model=model_id)
        return LeadQualificationService(llm_provider=provider, prompt_version=prompt_version), None

    raise ValueError(f"Unsupported evaluation mode '{mode}'. Expected 'offline' or 'live'.")
