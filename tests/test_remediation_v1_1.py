"""Tests for Controlled Remediation v1.1.0 (contradictions, budget_status, timeline, evidence, 429 retries)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from app.llm.exceptions import LLMProviderError
from app.llm.gemini import (
    GeminiLLMProvider,
    _extract_retry_delay_seconds,
    _is_non_retryable_exception,
    _is_rate_limit_exception,
)
from app.prompts.qualification import (
    QUALIFICATION_PROMPT_V1_1_0,
    QUALIFICATION_PROMPT_VERSION,
    get_qualification_system_prompt,
)
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.qualification import (
    BudgetStatus,
    EvidenceItem,
    LeadQualificationResult,
    QualificationLevel,
    QualificationLLMOutput,
    TimelineDetail,
)
from app.services.qualification import (
    EvidenceVerificationError,
    LeadQualificationService,
    normalize_timeline_detail,
)
from app.services.scoring import LeadScoringService


def _lead(message: str) -> CanonicalLead:
    return CanonicalLead(
        lead_id="11111111-1111-4111-8111-111111111111",
        source=LeadSource.WEBSITE,
        name="Alex Rivera",
        email="alex@example.com",
        phone="+14155550192",
        company="Rivera Studio",
        message=message,
        created_at=datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc),
    )


def _qual(**overrides: Any) -> LeadQualificationResult:
    base: dict[str, Any] = {
        "intent": QualificationLevel.HIGH,
        "budget": 30000.0,
        "budget_status": BudgetStatus.APPROVED,
        "currency": "USD",
        "timeline": TimelineDetail(raw_text="this month", timeframe_category="within_weeks"),
        "urgency": QualificationLevel.HIGH,
        "company_size": 40,
        "industry": "SaaS",
        "requirements": ["lead routing"],
        "decision_maker_likelihood": QualificationLevel.HIGH,
        "pain_points": ["manual triage"],
        "missing_information": [],
        "confidence": 0.9,
        "evidence": [EvidenceItem(field="timeline", quote="this month")],
        "contradictions_detected": False,
        "contradiction_reasons": [],
        "conflicting_evidence": [],
        "reasoning": "Clear signals.",
        "prompt_version": QUALIFICATION_PROMPT_V1_1_0,
        "qualification_status": "success",
    }
    base.update(overrides)
    return LeadQualificationResult(**base)


def test_budget_status_approved_not_approved_unknown_and_contradictory() -> None:
    scoring = LeadScoringService()
    lead = _lead("We have a $40,000 budget, although finance froze spend so $0 is available this month.")

    # APPROVED -> 15/15
    r_app = scoring.score(lead, _qual(budget=40000.0, budget_status=BudgetStatus.APPROVED))
    assert r_app.factor_scores["budget_readiness"] == 15

    # NOT_APPROVED -> 0/15 even if a number was mentioned
    r_not = scoring.score(lead, _qual(budget=0.0, budget_status=BudgetStatus.NOT_APPROVED))
    assert r_not.factor_scores["budget_readiness"] == 0

    # UNKNOWN -> 0/15
    r_unk = scoring.score(lead, _qual(budget=None, budget_status=BudgetStatus.UNKNOWN))
    assert r_unk.factor_scores["budget_readiness"] == 0

    # CONTRADICTORY -> 0/15 AND review_required=True
    r_con = scoring.score(
        lead,
        _qual(
            budget=40000.0,
            budget_status=BudgetStatus.CONTRADICTORY,
            contradictions_detected=True,
            contradiction_reasons=["Conflicting budget: $40,000 vs $0 frozen spend."],
        ),
    )
    assert r_con.factor_scores["budget_readiness"] == 0
    assert r_con.review_required is True
    assert any("Contradictory budget" in r for r in r_con.review_reasons)


@pytest.mark.parametrize(
    ("raw_text", "expected_category"),
    [
        ("immediately", "immediate"),
        ("this week", "within_days"),
        ("within 7 days", "within_days"),
        ("this month", "within_weeks"),
        ("within 2 weeks", "within_weeks"),
        ("next month", "within_months"),
        ("within 3 months", "within_months"),
        ("Q3", "this_quarter"),
        ("later this year", "long_term"),
        ("flexible / no rush", "flexible"),
    ],
)
def test_deterministic_timeline_normalization(raw_text: str, expected_category: str) -> None:
    tl = TimelineDetail(raw_text=raw_text, timeframe_category="unknown")
    norm = normalize_timeline_detail(tl)
    assert norm is not None
    assert norm.timeframe_category == expected_category


def test_urgency_vs_long_term_timeline_contradiction_triggers_review() -> None:
    scoring = LeadScoringService()
    lead = _lead("Super urgent! Probably later this year.")
    qual = _qual(
        timeline=TimelineDetail(raw_text="later this year", timeframe_category="long_term"),
        urgency=QualificationLevel.HIGH,
        evidence=[EvidenceItem(field="timeline", quote="later this year")],
    )
    res = scoring.score(lead, qual)
    assert res.review_required is True
    assert any("Contradictory urgency/timeline" in r for r in res.review_reasons)


def test_evidence_validation_allows_case_whitespace_but_rejects_paraphrase() -> None:
    service = LeadQualificationService(llm_provider=None)  # type: ignore[arg-type]
    msg = "We need automated lead scoring immediately to prioritize enterprise deals."

    # Case & extra whitespace normalization passes
    service._verify_evidence(
        [EvidenceItem(field="req", quote="  TO   PRIORITIZE ENTERPRISE DEALS. ")],
        msg,
    )

    # Minor paraphrase ('need to prioritize enterprise deals') is strictly rejected
    with pytest.raises(EvidenceVerificationError):
        service._verify_evidence(
            [EvidenceItem(field="req", quote="need to prioritize enterprise deals")],
            msg,
        )


def test_prompt_v1_1_0_coexists_with_v1_0_0() -> None:
    p10 = get_qualification_system_prompt(QUALIFICATION_PROMPT_VERSION)
    p11 = get_qualification_system_prompt(QUALIFICATION_PROMPT_V1_1_0)
    assert p10 != p11
    assert "v1.1.0" in p11
    assert "CONTRADICTORY" in p11


def test_gemini_429_retry_and_non_retryable_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.llm.gemini.time.sleep", lambda _s: None)

    assert _is_rate_limit_exception(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert _extract_retry_delay_seconds(RuntimeError("Please retry in 13.74s.")) == 13.74
    assert _is_non_retryable_exception(RuntimeError("404 NOT_FOUND"))
    assert _is_non_retryable_exception(RuntimeError("401 UNAUTHENTICATED"))

    # 1. Succeeds on 2nd attempt after 429 and increments total_retries
    attempts = {"count": 0}

    class _FlakyModels:
        def generate_content(self, **_kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED. Please retry in 1s.")
            return SimpleNamespace(text='{"ok": true}')

    provider = GeminiLLMProvider(
        api_key="dummy",
        model="gemini-3.1-flash-lite",
        max_retries=2,
        client=SimpleNamespace(models=_FlakyModels()),
    )
    out = provider.generate_structured_json(
        system_prompt="s",
        user_prompt="u",
        response_schema=QualificationLLMOutput,
    )
    assert out == '{"ok": true}'
    assert provider.total_retries == 1

    # 2. Permanent 404 fails immediately without retrying
    not_found_attempts = {"count": 0}

    class _NotFoundModels:
        def generate_content(self, **_kwargs):
            not_found_attempts["count"] += 1
            raise RuntimeError("404 NOT_FOUND")

    provider_404 = GeminiLLMProvider(
        api_key="dummy",
        model="bad-model",
        max_retries=3,
        client=SimpleNamespace(models=_NotFoundModels()),
    )
    with pytest.raises(LLMProviderError):
        provider_404.generate_structured_json(
            system_prompt="s",
            user_prompt="u",
            response_schema=QualificationLLMOutput,
        )
    assert not_found_attempts["count"] == 1
    assert provider_404.total_retries == 0
