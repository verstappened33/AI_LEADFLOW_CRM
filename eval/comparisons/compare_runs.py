"""Compare two or more saved EvaluationReport JSON files across models/prompts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.schemas.evaluation import EvaluationReport


def compare_reports(report_paths: list[Path]) -> str:
    """Load saved EvaluationReport JSON files and render a Markdown comparison table."""
    reports = [
        EvaluationReport.model_validate_json(p.read_text(encoding="utf-8"))
        for p in report_paths
    ]
    lines = [
        "# Evaluation Run Comparison",
        "",
        "| Run ID | Mode | Model | Prompt Version | Accuracy | Macro F1 | Review F1 | Avg Latency (ms) | Failures |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in reports:
        lines.append(
            f"| `{r.run_id}` | `{r.mode}` | `{r.model_id}` | `{r.prompt_version}` | "
            f"{r.classification_metrics['overall_accuracy']:.2%} | "
            f"{r.classification_metrics['macro_f1']:.4f} | "
            f"{r.review_metrics['f1']:.4f} | "
            f"{r.average_latency_ms:.2f} | "
            f"{len(r.failure_cases)} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare saved evaluation report JSON files.")
    parser.add_argument("reports", nargs="+", type=Path, help="Paths to JSON evaluation reports.")
    parser.add_argument("--out", type=Path, default=None, help="Optional output Markdown path.")
    args = parser.parse_args()

    md = compare_reports(args.reports)
    if args.out is not None:
        args.out.write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
