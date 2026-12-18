"""Tests for confusion matrix, precision/recall/F1, and review-required metrics."""

from __future__ import annotations

from app.schemas.lead import LeadSource
from app.schemas.scoring import LeadClassification
from eval.metrics.classification import (
    compute_classification_metrics,
    compute_review_metrics,
)
from eval.schemas.evaluation import LeadEvaluationItem


def _item(
    lead_id: str,
    exp: LeadClassification,
    pred: LeadClassification,
    exp_rev: bool = False,
    pred_rev: bool = False,
) -> LeadEvaluationItem:
    return LeadEvaluationItem(
        lead_id=lead_id,
        source=LeadSource.WEBSITE,
        scenario_category="test",
        expected_classification=exp,
        predicted_classification=pred,
        expected_review_required=exp_rev,
        predicted_review_required=pred_rev,
        score=85 if pred == LeadClassification.HOT else 60 if pred == LeadClassification.WARM else 20,
        qualification_confidence=0.9,
        qualification_succeeded=True,
        evidence_verified=True,
        ground_truth_qualification={},
    )


def test_confusion_matrix_and_f1_metrics() -> None:
    items = [
        _item("1", LeadClassification.HOT, LeadClassification.HOT, True, True),
        _item("2", LeadClassification.HOT, LeadClassification.WARM, True, False),
        _item("3", LeadClassification.WARM, LeadClassification.WARM, False, False),
        _item("4", LeadClassification.COLD, LeadClassification.COLD, False, True),
    ]
    cls_m = compute_classification_metrics(items)
    assert cls_m["end_to_end_accuracy"] == 0.75
    assert cls_m["evaluated_accuracy"] == 0.75
    assert cls_m["overall_accuracy"] == 0.75
    assert cls_m["failed_items"] == 0
    assert cls_m["confusion_matrix"]["HOT"]["HOT"] == 1
    assert cls_m["confusion_matrix"]["HOT"]["WARM"] == 1
    assert cls_m["per_class"]["HOT"]["precision"] == 1.0
    assert cls_m["per_class"]["HOT"]["recall"] == 0.5

    rev_m = compute_review_metrics(items)
    assert rev_m["tp"] == 1
    assert rev_m["fp"] == 1
    assert rev_m["fn"] == 1
    assert rev_m["tn"] == 1
    assert rev_m["f1"] == 0.5


def test_metrics_with_partial_and_total_api_failures() -> None:
    failed_item = LeadEvaluationItem(
        lead_id="fail-1",
        source=LeadSource.WEBSITE,
        scenario_category="test",
        expected_classification=LeadClassification.HOT,
        predicted_classification=None,
        expected_review_required=False,
        predicted_review_required=None,
        score=None,
        qualification_confidence=None,
        qualification_succeeded=False,
        evidence_verified=False,
        error_message="Timeout",
        ground_truth_qualification={},
    )

    # 1. Partial failure: 2 correct, 2 failed -> evaluated=100%, end_to_end=50%
    partial = [
        _item("1", LeadClassification.HOT, LeadClassification.HOT),
        _item("2", LeadClassification.COLD, LeadClassification.COLD),
        failed_item,
        failed_item.model_copy(update={"lead_id": "fail-2"}),
    ]
    pm = compute_classification_metrics(partial)
    assert pm["total_items"] == 4
    assert pm["evaluated_items"] == 2
    assert pm["failed_items"] == 2
    assert pm["evaluated_accuracy"] == 1.0
    assert pm["end_to_end_accuracy"] == 0.5

    # 2. Total failure: 0 evaluated, 2 failed -> both accuracies 0.0
    total_fail = [failed_item, failed_item.model_copy(update={"lead_id": "fail-2"})]
    tm = compute_classification_metrics(total_fail)
    assert tm["total_items"] == 2
    assert tm["evaluated_items"] == 0
    assert tm["failed_items"] == 2
    assert tm["evaluated_accuracy"] == 0.0
    assert tm["end_to_end_accuracy"] == 0.0
