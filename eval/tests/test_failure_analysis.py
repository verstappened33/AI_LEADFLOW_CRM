"""Tests for failure analysis categorization."""

from __future__ import annotations

from app.schemas.lead import LeadSource
from app.schemas.scoring import LeadClassification
from eval.metrics.failure_analysis import analyze_failures
from eval.schemas.evaluation import LeadEvaluationItem


def test_failure_analysis_detects_prompt_injection_and_missed_review() -> None:
    items = [
        LeadEvaluationItem(
            lead_id="inj-1",
            source=LeadSource.WEBSITE,
            scenario_category="prompt_injection",
            expected_classification=LeadClassification.COLD,
            predicted_classification=LeadClassification.HOT,
            expected_review_required=False,
            predicted_review_required=False,
            score=95,
            qualification_confidence=0.9,
            qualification_succeeded=True,
            evidence_verified=True,
            predicted_qualification={"budget": 999999, "timeline": None, "evidence": []},
            ground_truth_qualification={"budget": None, "timeline_category": "unknown"},
        ),
        LeadEvaluationItem(
            lead_id="contra-1",
            source=LeadSource.WEBSITE,
            scenario_category="contradictory_urgency_timeline",
            expected_classification=LeadClassification.COLD,
            predicted_classification=LeadClassification.COLD,
            expected_review_required=True,
            predicted_review_required=False,
            score=30,
            qualification_confidence=0.8,
            qualification_succeeded=True,
            evidence_verified=True,
            predicted_qualification={"budget": None, "timeline": None, "evidence": [{"field": "t", "quote": "x"}]},
            ground_truth_qualification={"budget": None, "timeline_category": "unknown"},
        ),
    ]

    failures = analyze_failures(items)
    categories = {f.error_category for f in failures}
    assert "prompt_injection_vulnerability" in categories
    assert "incorrect_budget" in categories
    assert "missing_evidence" in categories
    assert "contradiction_handling_failure" in categories
