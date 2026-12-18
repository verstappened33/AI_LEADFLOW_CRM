"""Qualification field extraction metrics."""

from __future__ import annotations

from typing import Any

from eval.schemas.evaluation import LeadEvaluationItem


def _safe_rate(hits: int, total: int) -> float:
    return round(hits / total, 4) if total > 0 else 0.0


def _norm_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip().lower()
    return s or None


def _budget_matches(gt_budget: float | None, pred_budget: float | None) -> bool:
    if gt_budget is None and pred_budget is None:
        return True
    if gt_budget is None or pred_budget is None:
        return False
    # Exact or within 1% numeric tolerance for float formatting
    if gt_budget == 0:
        return pred_budget == 0
    return abs(gt_budget - pred_budget) / max(abs(gt_budget), 1.0) <= 0.01


def _industry_matches(gt_industry: str | None, pred_industry: str | None) -> bool:
    g = _norm_str(gt_industry)
    p = _norm_str(pred_industry)
    if g is None and p is None:
        return True
    if g is None or p is None:
        return False
    # Documented free-text rule: case-insensitive exact or containment match
    return g == p or g in p or p in g


def compute_extraction_metrics(items: list[LeadEvaluationItem]) -> dict[str, Any]:
    """Measure qualification extraction accuracy, evidence verification, and schema validity."""
    total = len(items)
    succeeded = [i for i in items if i.qualification_succeeded and i.predicted_qualification]
    n = len(succeeded)

    intent_hits = 0
    budget_hits = 0
    currency_hits = 0
    timeline_hits = 0
    company_size_hits = 0
    industry_hits = 0
    dm_hits = 0
    missing_info_hits = 0

    for item in succeeded:
        pred = item.predicted_qualification or {}
        gt = item.ground_truth_qualification

        if _norm_str(pred.get("intent")) == _norm_str(gt.get("intent")):
            intent_hits += 1
        if _budget_matches(gt.get("budget"), pred.get("budget")):
            budget_hits += 1
        if _norm_str(pred.get("currency")) == _norm_str(gt.get("currency")):
            currency_hits += 1

        pred_tl = pred.get("timeline")
        pred_tl_cat = pred_tl.get("timeframe_category") if isinstance(pred_tl, dict) else "unknown"
        if _norm_str(pred_tl_cat) == _norm_str(gt.get("timeline_category", "unknown")):
            timeline_hits += 1

        if pred.get("company_size") == gt.get("company_size"):
            company_size_hits += 1
        if _industry_matches(gt.get("industry"), pred.get("industry")):
            industry_hits += 1
        if _norm_str(pred.get("decision_maker_likelihood")) == _norm_str(
            gt.get("decision_maker_likelihood")
        ):
            dm_hits += 1

        # Missing information detection: check recall of expected missing fields
        expected_missing = {_norm_str(m) for m in gt.get("expected_missing_information", []) if m}
        pred_missing = {_norm_str(m) for m in pred.get("missing_information", []) if m}
        if not expected_missing:
            missing_info_hits += 1
        elif any(em in pred_missing for em in expected_missing):
            missing_info_hits += 1

    evidence_passes = sum(1 for i in items if i.evidence_verified)

    return {
        "total_items": total,
        "structured_output_validation_rate": _safe_rate(n, total),
        "evidence_verification_pass_rate": _safe_rate(evidence_passes, total),
        "intent_accuracy": _safe_rate(intent_hits, n),
        "budget_accuracy": _safe_rate(budget_hits, n),
        "currency_accuracy": _safe_rate(currency_hits, n),
        "timeline_accuracy": _safe_rate(timeline_hits, n),
        "company_size_accuracy": _safe_rate(company_size_hits, n),
        "industry_accuracy": _safe_rate(industry_hits, n),
        "decision_maker_accuracy": _safe_rate(dm_hits, n),
        "missing_information_detection_rate": _safe_rate(missing_info_hits, n),
    }
