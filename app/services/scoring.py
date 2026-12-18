"""Step 4: Generic, configurable, deterministic AI Lead Scoring & Classification Engine.

Separates:
- Buying readiness (0-80 points across 6 readiness factors)
- Business fit (0-20 points against an optional ICPProfile; neutral 10/20 when unconfigured)
- Overall weighted score (0-100 = buying_readiness_score + business_fit_score)
- Classification (HOT / WARM / COLD) independent of human-review guardrails
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.schemas.lead import CanonicalLead
from app.schemas.qualification import (
    BudgetStatus,
    LeadQualificationResult,
    QualificationLevel,
)
from app.schemas.scoring import (
    ICPProfile,
    LeadClassification,
    ScoringPreferences,
    ScoringResult,
)

SCORING_VERSION = "lead-scoring-v1.0.0"

MAXIMUM_FACTOR_SCORES: dict[str, int] = {
    "buying_readiness": 25,
    "budget_readiness": 15,
    "timeline_and_urgency": 15,
    "business_fit": 20,
    "decision_authority": 10,
    "requirements_clarity": 10,
    "information_completeness": 5,
}

NEUTRAL_BUSINESS_FIT_SCORE = 10

_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


class LeadScoringService:
    """Deterministic Python scoring engine operating on CanonicalLead + LeadQualificationResult."""

    def __init__(
        self,
        *,
        default_preferences: ScoringPreferences | None = None,
        scoring_version: str = SCORING_VERSION,
    ) -> None:
        self._default_preferences = default_preferences or ScoringPreferences()
        self._scoring_version = scoring_version

    def score(
        self,
        lead: CanonicalLead,
        qualification: LeadQualificationResult,
        icp_profile: ICPProfile | None = None,
        *,
        scored_at: datetime | None = None,
    ) -> ScoringResult:
        """Compute a deterministic, reproducible score, classification, and review flags."""
        preferences = (
            icp_profile.scoring_preferences
            if icp_profile is not None
            else self._default_preferences
        )

        review_reasons: list[str] = []

        # 1. Buying readiness (0-25)
        buying_pts, buying_exp = self._score_buying_readiness(qualification)

        # 2. Budget readiness (0-15)
        budget_pts, budget_exp = self._score_budget_readiness(qualification)

        # 3. Timeline and urgency (0-15)
        timeline_pts, timeline_exp, timeline_contradiction = self._score_timeline_and_urgency(
            qualification
        )
        if timeline_contradiction:
            review_reasons.append(timeline_contradiction)

        # 4. Business fit (0-20; neutral 10/20 when unconfigured)
        fit_pts, fit_exp = self._score_business_fit(lead, qualification, icp_profile)

        # 5. Decision authority (0-10)
        authority_pts, authority_exp = self._score_decision_authority(qualification)

        # 6. Requirements clarity (0-10)
        req_pts, req_exp = self._score_requirements_clarity(qualification)

        # 7. Information completeness (0-5)
        info_pts, info_exp = self._score_information_completeness(lead)

        factor_scores = {
            "buying_readiness": buying_pts,
            "budget_readiness": budget_pts,
            "timeline_and_urgency": timeline_pts,
            "business_fit": fit_pts,
            "decision_authority": authority_pts,
            "requirements_clarity": req_pts,
            "information_completeness": info_pts,
        }
        factor_explanations = {
            "buying_readiness": buying_exp,
            "budget_readiness": budget_exp,
            "timeline_and_urgency": timeline_exp,
            "business_fit": fit_exp,
            "decision_authority": authority_exp,
            "requirements_clarity": req_exp,
            "information_completeness": info_exp,
        }

        buying_readiness_score = (
            buying_pts + budget_pts + timeline_pts + authority_pts + req_pts + info_pts
        )
        business_fit_score = fit_pts
        total_score = max(0, min(100, buying_readiness_score + business_fit_score))

        # Classification (independent of review_required)
        if total_score >= preferences.hot_threshold:
            classification = LeadClassification.HOT
        elif total_score >= preferences.warm_threshold:
            classification = LeadClassification.WARM
        else:
            classification = LeadClassification.COLD

        # Guardrails: confidence, evidence, contradictions, missing critical data
        self._apply_guardrails(
            lead=lead,
            qualification=qualification,
            total_score=total_score,
            classification=classification,
            preferences=preferences,
            review_reasons=review_reasons,
        )

        return ScoringResult(
            lead_id=lead.lead_id,
            score=total_score,
            classification=classification,
            buying_readiness_score=buying_readiness_score,
            business_fit_score=business_fit_score,
            factor_scores=factor_scores,
            maximum_factor_scores=dict(MAXIMUM_FACTOR_SCORES),
            factor_explanations=factor_explanations,
            qualification_confidence=qualification.confidence,
            review_required=len(review_reasons) > 0,
            review_reasons=review_reasons,
            icp_profile_id=icp_profile.profile_id if icp_profile is not None else None,
            icp_snapshot=icp_profile.model_dump(mode="json") if icp_profile is not None else None,
            scoring_version=self._scoring_version,
            scored_at=scored_at or datetime.now(timezone.utc),
        )

    def _score_buying_readiness(
        self,
        qualification: LeadQualificationResult,
    ) -> tuple[int, str]:
        intent = qualification.intent
        if intent == QualificationLevel.HIGH:
            return 25, "High explicit buying intent supported by qualification output (25/25)."
        if intent == QualificationLevel.MEDIUM:
            return 15, "Moderate buying intent; evaluating or comparing options (15/25)."
        if intent == QualificationLevel.LOW:
            return 0, "Low buying intent (e.g., general research or non-buying inquiry) (0/25)."
        return 5, "Unknown buying intent; minimal baseline credit without unsupported bonus (5/25)."

    def _score_budget_readiness(
        self,
        qualification: LeadQualificationResult,
    ) -> tuple[int, str]:
        if qualification.budget_status == BudgetStatus.CONTRADICTORY:
            return 0, "Contradictory budget statements detected; no budget points awarded (0/15)."
        if qualification.budget_status == BudgetStatus.NOT_APPROVED:
            return 0, "Budget explicitly not approved or unavailable (0/15)."
        if qualification.budget_status == BudgetStatus.UNKNOWN:
            return 0, "Budget status unknown; no unsupported bonus awarded (0/15)."
        if qualification.budget is None:
            return 0, "Budget not stated; no unsupported bonus awarded (0/15)."
        if qualification.budget <= 0:
            return 0, "Budget explicitly unavailable or zero (0/15)."
        if qualification.currency:
            return (
                15,
                f"Explicit budget ({qualification.budget:g} {qualification.currency}) stated (15/15).",
            )
        return (
            12,
            f"Explicit numeric budget ({qualification.budget:g}) stated without currency (12/15).",
        )

    def _score_timeline_and_urgency(
        self,
        qualification: LeadQualificationResult,
    ) -> tuple[int, str, str | None]:
        timeline_map = {
            "immediate": 10,
            "within_days": 10,
            "within_weeks": 9,
            "within_months": 7,
            "this_quarter": 6,
            "this_year": 3,
            "long_term": 3,
            "flexible": 2,
            "unknown": 0,
        }
        urgency_map = {
            QualificationLevel.HIGH: 5,
            QualificationLevel.MEDIUM: 3,
            QualificationLevel.LOW: 1,
            QualificationLevel.UNKNOWN: 0,
        }

        category = (
            qualification.timeline.timeframe_category
            if qualification.timeline is not None
            else "unknown"
        )
        timeline_pts = timeline_map.get(category, 0)
        urgency_pts = urgency_map[qualification.urgency]
        contradiction: str | None = None

        # Guardrail: distinguish genuine urgency from distant/ungrounded urgency (e.g. "urgent next year")
        if qualification.urgency == QualificationLevel.HIGH and category in (
            "this_year",
            "long_term",
            "flexible",
            "unknown",
        ):
            urgency_pts = min(urgency_pts, 1)
            contradiction = (
                f"Contradictory urgency/timeline: urgency is 'high' while timeline category is '{category}'."
            )

        total = min(15, timeline_pts + urgency_pts)
        explanation = (
            f"Timeline category '{category}' ({timeline_pts}/10) + "
            f"urgency '{qualification.urgency.value}' ({urgency_pts}/5) = {total}/15."
        )
        return total, explanation, contradiction

    def _score_business_fit(
        self,
        lead: CanonicalLead,
        qualification: LeadQualificationResult,
        icp_profile: ICPProfile | None,
    ) -> tuple[int, str]:
        if icp_profile is None:
            return (
                NEUTRAL_BUSINESS_FIT_SCORE,
                "No ICP profile configured; applied neutral default (10/20). Business fit is unconfigured.",
            )

        criteria_results: list[tuple[str, float]] = []

        # 1. Target industries
        if icp_profile.target_industries:
            lead_industry = _normalize_text(qualification.industry or "")
            targets = [_normalize_text(i) for i in icp_profile.target_industries if i.strip()]
            matched = bool(
                lead_industry and any(t in lead_industry or lead_industry in t for t in targets)
            )
            criteria_results.append(("industry", 1.0 if matched else 0.0))

        # 2. Company size ranges
        if icp_profile.company_size_ranges:
            size = qualification.company_size
            matched = bool(
                size is not None and any(r.contains(size) for r in icp_profile.company_size_ranges)
            )
            criteria_results.append(("company_size", 1.0 if matched else 0.0))

        # 3. Minimum / preferred budget
        if icp_profile.minimum_budget is not None or icp_profile.preferred_budget is not None:
            budget = qualification.budget
            if budget is None or budget <= 0:
                budget_ratio = 0.0
            elif icp_profile.preferred_budget is not None and budget >= icp_profile.preferred_budget:
                budget_ratio = 1.0
            elif icp_profile.minimum_budget is not None and budget >= icp_profile.minimum_budget:
                budget_ratio = 0.6 if icp_profile.preferred_budget is not None else 1.0
            else:
                budget_ratio = 0.0
            criteria_results.append(("budget_fit", budget_ratio))

        # 4. Target requirements overlap
        if icp_profile.target_requirements:
            lead_reqs = [_normalize_text(r) for r in qualification.requirements if r.strip()]
            target_reqs = [_normalize_text(r) for r in icp_profile.target_requirements if r.strip()]
            matched = any(
                tr in lr or lr in tr for lr in lead_reqs for tr in target_reqs
            )
            criteria_results.append(("requirements_fit", 1.0 if matched else 0.0))

        # 5. Target geographies
        if icp_profile.target_geographies:
            searchable = _normalize_text(
                f"{lead.message or ''} {lead.source_metadata}"
            )
            targets = [_normalize_text(g) for g in icp_profile.target_geographies if g.strip()]
            matched = any(g in searchable for g in targets)
            criteria_results.append(("geography", 1.0 if matched else 0.0))

        if not criteria_results:
            return (
                NEUTRAL_BUSINESS_FIT_SCORE,
                f"ICP profile '{icp_profile.profile_name}' has no active fit criteria; applied neutral default (10/20).",
            )

        avg_fit = sum(score for _, score in criteria_results) / len(criteria_results)
        points = int(round(avg_fit * MAXIMUM_FACTOR_SCORES["business_fit"]))
        summary = ", ".join(f"{name}={val:.0%}" for name, val in criteria_results)
        return (
            points,
            f"Evaluated against ICP '{icp_profile.profile_name}' ({summary}) = {points}/20.",
        )

    def _score_decision_authority(
        self,
        qualification: LeadQualificationResult,
    ) -> tuple[int, str]:
        authority_map = {
            QualificationLevel.HIGH: (10, "Identified decision-maker likelihood is high (10/10)."),
            QualificationLevel.MEDIUM: (6, "Moderate purchase influence likelihood (6/10)."),
            QualificationLevel.LOW: (2, "Low decision authority / end-user inquiry (2/10)."),
            QualificationLevel.UNKNOWN: (0, "Decision authority unknown; no unsupported bonus (0/10)."),
        }
        return authority_map[qualification.decision_maker_likelihood]

    def _score_requirements_clarity(
        self,
        qualification: LeadQualificationResult,
    ) -> tuple[int, str]:
        req_count = len([r for r in qualification.requirements if r.strip()])
        pain_count = len([p for p in qualification.pain_points if p.strip()])

        if req_count >= 2 or (req_count >= 1 and pain_count >= 1):
            return (
                10,
                f"Clear requirements ({req_count}) and pain points ({pain_count}) described (10/10).",
            )
        if req_count == 1:
            return 6, "Single requirement stated without detailed pain points (6/10)."
        if pain_count >= 1:
            return 4, "Pain point mentioned without explicit functional requirements (4/10)."
        return 0, "No explicit requirements or pain points stated (0/10)."

    def _score_information_completeness(self, lead: CanonicalLead) -> tuple[int, str]:
        pts = 0
        present: list[str] = []
        if lead.name and lead.name.strip() and lead.name.strip().lower() != "unknown":
            pts += 1
            present.append("name")
        if lead.email and lead.email.strip():
            pts += 1
            present.append("email")
        if lead.phone and lead.phone.strip():
            pts += 1
            present.append("phone")
        if lead.company and lead.company.strip():
            pts += 1
            present.append("company")
        if lead.message and len(lead.message.strip()) >= 15:
            pts += 1
            present.append("message")
        return pts, f"Available lead fields ({', '.join(present) or 'none'}) = {pts}/5."

    def _apply_guardrails(
        self,
        *,
        lead: CanonicalLead,
        qualification: LeadQualificationResult,
        total_score: int,
        classification: LeadClassification,
        preferences: ScoringPreferences,
        review_reasons: list[str],
    ) -> None:
        # 1. Low qualification confidence
        if qualification.confidence < preferences.confidence_threshold:
            review_reasons.append(
                f"Qualification confidence ({qualification.confidence:.2f}) is below threshold "
                f"({preferences.confidence_threshold:.2f})."
            )

        # 2. Evidence verification against original lead message
        normalized_msg = _normalize_text(lead.message or "")
        unmatched = [
            item.quote
            for item in qualification.evidence
            if not normalized_msg or _normalize_text(item.quote) not in normalized_msg
        ]
        if unmatched:
            review_reasons.append(
                "Unsupported extraction: evidence quote(s) not found in original lead message."
            )

        # 3. Contradiction checks
        if qualification.budget_status == BudgetStatus.CONTRADICTORY:
            review_reasons.append(
                "Contradictory budget status detected; human review required."
            )

        if qualification.contradictions_detected:
            if qualification.contradiction_reasons:
                for reason in qualification.contradiction_reasons:
                    if reason not in review_reasons:
                        review_reasons.append(f"Contradiction detected: {reason}")
            else:
                review_reasons.append("Material contradiction detected in lead qualification.")

        if (
            qualification.intent == QualificationLevel.LOW
            and qualification.urgency == QualificationLevel.HIGH
        ):
            review_reasons.append(
                "Contradictory signals: buying intent is 'low' while urgency is 'high'."
            )

        missing_lower = {m.strip().lower() for m in qualification.missing_information}
        if qualification.budget is not None and qualification.budget > 0 and "budget" in missing_lower:
            review_reasons.append(
                "Contradictory signals: numeric budget extracted while 'budget' is flagged as missing."
            )

        # 4. Insufficient evidence for a HOT classification
        if classification == LeadClassification.HOT and not qualification.evidence:
            review_reasons.append(
                "HOT classification has no supporting evidence quotes from the lead message."
            )
