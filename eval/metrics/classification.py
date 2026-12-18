"""Classification and review-required metrics (confusion matrix, precision, recall, F1)."""

from __future__ import annotations

from typing import Any

from app.schemas.scoring import LeadClassification
from eval.schemas.evaluation import LeadEvaluationItem

CLASSES = [
    LeadClassification.HOT.value,
    LeadClassification.WARM.value,
    LeadClassification.COLD.value,
]


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def compute_classification_metrics(items: list[LeadEvaluationItem]) -> dict[str, Any]:
    """Compute 3x3 confusion matrix, per-class P/R/F1, macro F1, weighted F1, and accuracy."""
    matrix: dict[str, dict[str, int]] = {
        expected: {predicted: 0 for predicted in CLASSES} for expected in CLASSES
    }
    evaluated = [item for item in items if item.predicted_classification is not None]
    failed_count = len(items) - len(evaluated)

    for item in evaluated:
        assert item.predicted_classification is not None
        matrix[item.expected_classification.value][item.predicted_classification.value] += 1

    per_class: dict[str, dict[str, Any]] = {}
    total_correct = 0
    total_evaluated = len(evaluated)

    for cls in CLASSES:
        tp = matrix[cls][cls]
        fp = sum(matrix[other][cls] for other in CLASSES if other != cls)
        fn = sum(matrix[cls][other] for other in CLASSES if other != cls)
        support = sum(matrix[cls].values())

        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        total_correct += tp

        per_class[cls] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "support": support,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    macro_f1 = _safe_div(sum(per_class[c]["f1"] for c in CLASSES), len(CLASSES))
    weighted_f1 = _safe_div(
        sum(per_class[c]["f1"] * per_class[c]["support"] for c in CLASSES),
        total_evaluated,
    )
    end_to_end_accuracy = _safe_div(total_correct, len(items))
    evaluated_accuracy = _safe_div(total_correct, total_evaluated)

    return {
        "total_items": len(items),
        "evaluated_items": total_evaluated,
        "failed_items": failed_count,
        "confusion_matrix": matrix,
        "per_class": per_class,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "end_to_end_accuracy": end_to_end_accuracy,
        "evaluated_accuracy": evaluated_accuracy,
        "overall_accuracy": end_to_end_accuracy,
    }


def compute_review_metrics(items: list[LeadEvaluationItem]) -> dict[str, Any]:
    """Compute binary precision, recall, and F1 for review_required escalation."""
    evaluated = [item for item in items if item.predicted_review_required is not None]
    tp = sum(1 for i in evaluated if i.expected_review_required and i.predicted_review_required)
    fp = sum(1 for i in evaluated if (not i.expected_review_required) and i.predicted_review_required)
    fn = sum(1 for i in evaluated if i.expected_review_required and (not i.predicted_review_required))
    tn = sum(1 for i in evaluated if (not i.expected_review_required) and (not i.predicted_review_required))

    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall)

    return {
        "evaluated_items": len(evaluated),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }
