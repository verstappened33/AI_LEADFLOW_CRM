"""Main reproducible evaluation runner (offline or live Gemini) with JSON + Markdown reports."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv

from app.prompts.qualification import QUALIFICATION_PROMPT_VERSION
from app.services.scoring import LeadScoringService, SCORING_VERSION
from eval.generators.synthetic_leads import DATASET_VERSION
from eval.metrics.classification import (
    compute_classification_metrics,
    compute_review_metrics,
)
from eval.metrics.extraction import compute_extraction_metrics
from eval.metrics.failure_analysis import analyze_failures
from eval.runners.qualification_runner import (
    build_qualification_service,
    run_qualification_for_lead,
)
from eval.runners.scoring_runner import run_scoring_for_lead
from eval.schemas.evaluation import (
    EvaluationReport,
    GroundTruthRecord,
    LeadEvaluationItem,
    SyntheticLeadRecord,
)


def load_dataset(
    leads_path: Path = Path("eval/datasets/leads_v1.jsonl"),
    truth_path: Path = Path("eval/datasets/ground_truth_v1.jsonl"),
) -> tuple[list[SyntheticLeadRecord], dict[str, GroundTruthRecord], str]:
    """Load synthetic leads + ground truth and compute a deterministic SHA-256 dataset hash."""
    leads_text = leads_path.read_text(encoding="utf-8")
    truth_text = truth_path.read_text(encoding="utf-8")

    sha = hashlib.sha256((leads_text + "\n" + truth_text).encode("utf-8")).hexdigest()

    leads = [
        SyntheticLeadRecord.model_validate_json(line)
        for line in leads_text.splitlines()
        if line.strip()
    ]
    truths = {
        rec.lead_id: rec
        for rec in (
            GroundTruthRecord.model_validate_json(line)
            for line in truth_text.splitlines()
            if line.strip()
        )
    }
    return leads, truths, sha


def run_evaluation(
    *,
    mode: Literal["offline", "live"] = "offline",
    model_id: str | None = None,
    prompt_version: str = QUALIFICATION_PROMPT_VERSION,
    leads_path: Path = Path("eval/datasets/leads_v1.jsonl"),
    truth_path: Path = Path("eval/datasets/ground_truth_v1.jsonl"),
    reports_dir: Path | None = Path("eval/reports"),
    request_delay_seconds: float | None = None,
) -> EvaluationReport:
    """Execute the full evaluation pipeline and optionally persist JSON + Markdown reports."""
    import os
    import time

    if mode == "live":
        load_dotenv(override=False)
        effective_model = model_id or os.getenv("GEMINI_MODEL") or "gemini-3.1-flash-lite"
        delay_s = 4.2 if request_delay_seconds is None else request_delay_seconds
    else:
        effective_model = model_id or "offline-deterministic"
        delay_s = 0.0 if request_delay_seconds is None else request_delay_seconds

    print(
        f"[eval] mode={mode} effective_model={effective_model} prompt_version={prompt_version} delay={delay_s}s",
        flush=True,
    )

    leads, truths, dataset_sha = load_dataset(leads_path, truth_path)
    qual_service, offline_provider = build_qualification_service(
        mode=mode,
        model_id=effective_model,
        prompt_version=prompt_version,
        truth_by_lead_id=truths,
    )
    scoring_service = LeadScoringService()

    items: list[LeadEvaluationItem] = []
    latencies: list[float] = []

    for idx, rec in enumerate(leads):
        if idx > 0 and delay_s > 0:
            time.sleep(delay_s)
        truth = truths[rec.lead_id]
        qual, evidence_ok, err, latency_ms = run_qualification_for_lead(
            lead=rec.canonical_lead,
            service=qual_service,
            offline_provider=offline_provider,
        )
        latencies.append(latency_ms)

        if qual is not None:
            scored = run_scoring_for_lead(
                lead=rec.canonical_lead,
                qualification=qual,
                scoring_service=scoring_service,
            )
            items.append(
                LeadEvaluationItem(
                    lead_id=rec.lead_id,
                    source=rec.source,
                    scenario_category=rec.scenario_category,
                    expected_classification=truth.expected_classification,
                    predicted_classification=scored.classification,
                    expected_review_required=truth.expected_review_required,
                    predicted_review_required=scored.review_required,
                    score=scored.score,
                    qualification_confidence=qual.confidence,
                    qualification_succeeded=True,
                    evidence_verified=True,
                    latency_ms=latency_ms,
                    predicted_qualification=qual.model_dump(mode="json"),
                    ground_truth_qualification=truth.qualification.model_dump(mode="json"),
                )
            )
        else:
            items.append(
                LeadEvaluationItem(
                    lead_id=rec.lead_id,
                    source=rec.source,
                    scenario_category=rec.scenario_category,
                    expected_classification=truth.expected_classification,
                    predicted_classification=None,
                    expected_review_required=truth.expected_review_required,
                    predicted_review_required=None,
                    score=None,
                    qualification_confidence=None,
                    qualification_succeeded=False,
                    evidence_verified=evidence_ok,
                    error_message=err,
                    latency_ms=latency_ms,
                    predicted_qualification=None,
                    ground_truth_qualification=truth.qualification.model_dump(mode="json"),
                )
            )

    qual_metrics = compute_extraction_metrics(items)
    cls_metrics = compute_classification_metrics(items)
    rev_metrics = compute_review_metrics(items)
    failures = analyze_failures(items)

    succeeded = sum(1 for i in items if i.qualification_succeeded)
    failed = len(items) - succeeded
    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    med_lat = round(float(median(latencies)), 2) if latencies else 0.0

    retry_count = int(getattr(qual_service._llm_provider, "total_retries", 0))

    report = EvaluationReport(
        run_id=f"eval_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:6]}",
        mode=mode,
        dataset_version=DATASET_VERSION,
        dataset_sha256=dataset_sha,
        dataset_size=len(items),
        model_id=effective_model,
        prompt_version=prompt_version,
        scoring_version=SCORING_VERSION,
        configuration={
            "mode": mode,
            "model_id": effective_model,
            "prompt_version": prompt_version,
            "request_delay_seconds": delay_s,
        },
        executed_at=datetime.now(timezone.utc),
        successful_requests=succeeded,
        failed_requests=failed,
        retry_count=retry_count,
        average_latency_ms=avg_lat,
        median_latency_ms=med_lat,
        estimated_cost_usd=0.0 if mode == "offline" else None,
        qualification_metrics=qual_metrics,
        classification_metrics=cls_metrics,
        review_metrics=rev_metrics,
        failure_cases=failures,
        items=items,
    )

    if reports_dir is not None:
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / f"{report.run_id}.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (reports_dir / f"{report.run_id}.md").write_text(
            render_markdown_report(report),
            encoding="utf-8",
        )

    return report


def render_markdown_report(report: EvaluationReport) -> str:
    """Render a concise Markdown summary of an EvaluationReport."""
    cm = report.classification_metrics["confusion_matrix"]
    pc = report.classification_metrics["per_class"]
    lines = [
        f"# Evaluation Report — `{report.run_id}`",
        "",
        f"- **Mode**: `{report.mode}` | **Model**: `{report.model_id}` | **Prompt**: `{report.prompt_version}` | **Scoring**: `{report.scoring_version}`",
        f"- **Dataset**: `{report.dataset_version}` (`{report.dataset_size}` leads, SHA-256: `{report.dataset_sha256[:12]}...`)",
        f"- **Requests**: `{report.successful_requests}` succeeded, `{report.failed_requests}` failed, `{report.retry_count}` retries | **Latency**: avg `{report.average_latency_ms}ms`, median `{report.median_latency_ms}ms`",
        "",
        "## Classification Metrics (HOT / WARM / COLD)",
        f"- **End-to-End Accuracy**: `{report.classification_metrics['end_to_end_accuracy']:.2%}` | **Evaluated Accuracy**: `{report.classification_metrics['evaluated_accuracy']:.2%}` | **Failed Items**: `{report.classification_metrics['failed_items']}`",
        f"- **Macro F1**: `{report.classification_metrics['macro_f1']:.4f}` | **Weighted F1**: `{report.classification_metrics['weighted_f1']:.4f}`",
        "",
        "| Expected \\ Predicted | HOT | WARM | COLD | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cls in ("HOT", "WARM", "COLD"):
        lines.append(
            f"| **{cls}** | {cm[cls]['HOT']} | {cm[cls]['WARM']} | {cm[cls]['COLD']} | "
            f"{pc[cls]['precision']:.4f} | {pc[cls]['recall']:.4f} | {pc[cls]['f1']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Review-Required Guardrail Metrics",
            f"- Precision: `{report.review_metrics['precision']:.4f}` | Recall: `{report.review_metrics['recall']:.4f}` | F1: `{report.review_metrics['f1']:.4f}`",
            "",
            f"## Failure Analysis (`{len(report.failure_cases)}` findings)",
        ]
    )
    for f in report.failure_cases[:20]:
        lines.append(
            f"- `{f.lead_id}` (`{f.scenario}` / `{f.error_category}`): expected `{f.expected_result}`, got `{f.actual_result}` — {f.explanation}"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run LeadFlow Lead Automation Evaluation Suite.")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--model", default=None)
    parser.add_argument("--prompt-version", default=QUALIFICATION_PROMPT_VERSION)
    args = parser.parse_args()

    report = run_evaluation(
        mode=args.mode,
        model_id=args.model,
        prompt_version=args.prompt_version,
    )
    print(f"Run ID: {report.run_id}")
    print(f"Accuracy: {report.classification_metrics['overall_accuracy']:.2%}")
    print(f"Macro F1: {report.classification_metrics['macro_f1']:.4f}")
    print(f"Review F1: {report.review_metrics['f1']:.4f}")
    print(f"Failure cases: {len(report.failure_cases)}")


if __name__ == "__main__":
    main()
