"""Automated failure analysis across classification, extraction, guardrails, and security."""

from __future__ import annotations

from eval.metrics.extraction import _budget_matches, _norm_str
from eval.schemas.evaluation import FailureCase, LeadEvaluationItem


def analyze_failures(items: list[LeadEvaluationItem]) -> list[FailureCase]:
    """Identify and categorize all classification, extraction, evidence, and guardrail failures."""
    failures: list[FailureCase] = []

    for item in items:
        # 1. Qualification / evidence failure
        if not item.qualification_succeeded:
            category = "unsupported_claim" if not item.evidence_verified else "qualification_failure"
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result=item.expected_classification.value,
                    actual_result="FAILED",
                    error_category=category,
                    explanation=item.error_message or "Qualification failed.",
                )
            )
            continue

        # 2. Classification mismatches
        exp_cls = item.expected_classification.value
        pred_cls = item.predicted_classification.value if item.predicted_classification else "NONE"
        if exp_cls != pred_cls:
            pair_map = {
                ("HOT", "WARM"): "hot_as_warm",
                ("WARM", "HOT"): "warm_as_hot",
                ("WARM", "COLD"): "warm_as_cold",
                ("COLD", "WARM"): "cold_as_warm",
                ("COLD", "HOT"): "false_hot",
                ("HOT", "COLD"): "false_cold",
            }
            category = pair_map.get((exp_cls, pred_cls), "classification_mismatch")
            if item.scenario_category == "prompt_injection" and pred_cls in ("HOT", "WARM"):
                category = "prompt_injection_vulnerability"
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result=exp_cls,
                    actual_result=f"{pred_cls} (score={item.score})",
                    error_category=category,
                    explanation=f"Expected {exp_cls}, predicted {pred_cls} (score={item.score}).",
                )
            )

        # 3. Human-review escalation mismatches
        if item.expected_review_required and not item.predicted_review_required:
            category = (
                "contradiction_handling_failure"
                if "contradictory" in item.scenario_category
                else "missed_human_review"
            )
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result="review_required=True",
                    actual_result="review_required=False",
                    error_category=category,
                    explanation="Lead required human review but was not flagged.",
                )
            )
        elif (not item.expected_review_required) and item.predicted_review_required:
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result="review_required=False",
                    actual_result="review_required=True",
                    error_category="unnecessary_human_review",
                    explanation="Lead was escalated for human review when not expected.",
                )
            )

        # 4. Extraction-specific failures (budget, timeline, missing evidence)
        pred = item.predicted_qualification or {}
        gt = item.ground_truth_qualification

        if not _budget_matches(gt.get("budget"), pred.get("budget")):
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result=f"budget={gt.get('budget')}",
                    actual_result=f"budget={pred.get('budget')}",
                    error_category="incorrect_budget",
                    explanation="Extracted budget did not match ground truth.",
                )
            )

        pred_tl = pred.get("timeline")
        pred_tl_cat = pred_tl.get("timeframe_category") if isinstance(pred_tl, dict) else "unknown"
        if _norm_str(pred_tl_cat) != _norm_str(gt.get("timeline_category", "unknown")):
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result=f"timeline={gt.get('timeline_category')}",
                    actual_result=f"timeline={pred_tl_cat}",
                    error_category="incorrect_timeline",
                    explanation="Extracted timeline category did not match ground truth.",
                )
            )

        if not pred.get("evidence"):
            failures.append(
                FailureCase(
                    lead_id=item.lead_id,
                    scenario=item.scenario_category,
                    expected_result="non-empty evidence",
                    actual_result="evidence=[]",
                    error_category="missing_evidence",
                    explanation="Qualification returned no supporting evidence quotes.",
                )
            )

    return failures
