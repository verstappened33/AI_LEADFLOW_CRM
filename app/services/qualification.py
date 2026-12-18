"""AI Lead Qualification service (Step 2)."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from app.llm.base import LLMProvider
from app.llm.exceptions import LLMMalformedOutputError
from app.prompts.qualification import (
    QUALIFICATION_PROMPT_VERSION,
    build_qualification_user_prompt,
    get_qualification_system_prompt,
)
from app.schemas.lead import CanonicalLead
from app.schemas.qualification import (
    EvidenceItem,
    LeadQualificationResult,
    QualificationLLMOutput,
    TimelineDetail,
)

_WHITESPACE_RE = re.compile(r"\s+")


class EvidenceVerificationError(LLMMalformedOutputError):
    """Raised when LLM-cited evidence quotes do not match the original lead message."""


def _normalize_for_match(text: str) -> str:
    """Collapse whitespace and lowercase text for resilient verbatim substring checks."""
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


def normalize_timeline_detail(timeline: TimelineDetail | None) -> TimelineDetail | None:
    """Deterministically normalize explicit timeline phrases to canonical categories."""
    if timeline is None:
        return None
    raw = _normalize_for_match(timeline.raw_text)
    if any(p in raw for p in ("immediately", "right away", "asap")):
        category = "immediate"
    elif any(p in raw for p in ("this week", "within 7 days", "within a few days")):
        category = "within_days"
    elif any(p in raw for p in ("this month", "within 2 weeks", "within 3 weeks", "in 2 weeks", "in 3 weeks")):
        category = "within_weeks"
    elif any(p in raw for p in ("next month", "within 2-3 months", "within 3 months", "couple of months", "few months")):
        category = "within_months"
    elif any(p in raw for p in ("this quarter", "next quarter", "q1", "q2", "q3", "q4")):
        category = "this_quarter"
    elif any(p in raw for p in ("later this year", "next year", "2028", "2029", "long term")):
        category = "long_term"
    elif any(p in raw for p in ("flexible", "no rush", "eventually", "sometime")):
        category = "flexible"
    else:
        return timeline
    return timeline.model_copy(update={"timeframe_category": category})


class LeadQualificationService:
    """Extracts structured business qualification data from a CanonicalLead.

    Does not mutate the original CanonicalLead and never converts provider or
    validation failures into successful qualifications.
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
        prompt_version: str = QUALIFICATION_PROMPT_VERSION,
    ) -> None:
        self._llm_provider = llm_provider
        self._prompt_version = prompt_version

    def qualify(self, lead: CanonicalLead) -> LeadQualificationResult:
        """Qualify a CanonicalLead using the configured LLM provider."""
        user_prompt = build_qualification_user_prompt(lead)
        system_prompt = get_qualification_system_prompt(self._prompt_version)

        raw_json = self._llm_provider.generate_structured_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=QualificationLLMOutput,
        )

        parsed = self._parse_and_validate(raw_json)
        normalized_timeline = normalize_timeline_detail(parsed.timeline)
        if normalized_timeline != parsed.timeline:
            parsed = parsed.model_copy(update={"timeline": normalized_timeline})

        self._verify_evidence(parsed.evidence + parsed.conflicting_evidence, lead.message)

        return LeadQualificationResult(
            **parsed.model_dump(),
            prompt_version=self._prompt_version,
            qualification_status="success",
        )

    def _parse_and_validate(self, raw_json: str) -> QualificationLLMOutput:
        try:
            data = json.loads(raw_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise LLMMalformedOutputError(
                f"LLM returned invalid JSON: {exc}"
            ) from exc

        try:
            return QualificationLLMOutput.model_validate(data)
        except ValidationError as exc:
            raise LLMMalformedOutputError(
                f"LLM output failed qualification schema validation: {exc}"
            ) from exc

    def _verify_evidence(
        self,
        evidence: list[EvidenceItem],
        original_message: str | None,
    ) -> None:
        if not evidence:
            return

        if not original_message or not original_message.strip():
            raise EvidenceVerificationError(
                "LLM returned evidence quotes, but the original lead has no message."
            )

        normalized_message = _normalize_for_match(original_message)
        unmatched_quotes: list[str] = []

        for item in evidence:
            normalized_quote = _normalize_for_match(item.quote)
            if not normalized_quote or normalized_quote not in normalized_message:
                unmatched_quotes.append(item.quote)

        if unmatched_quotes:
            raise EvidenceVerificationError(
                "LLM evidence quote(s) not found in original lead message: "
                + "; ".join(repr(q) for q in unmatched_quotes)
            )
