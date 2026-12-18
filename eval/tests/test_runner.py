"""Tests for offline evaluation runner, reproducibility, comparison, and live error handling."""

from __future__ import annotations

from pathlib import Path

from app.llm.base import LLMProvider
from app.llm.exceptions import LLMProviderError
from app.services.qualification import LeadQualificationService
from eval.comparisons.compare_runs import compare_reports
from eval.generators.synthetic_leads import write_dataset
from eval.runners.qualification_runner import run_qualification_for_lead
from eval.runners.run_evaluation import load_dataset, run_evaluation


class _AlwaysFailProvider(LLMProvider):
    def generate_structured_json(self, *, system_prompt, user_prompt, response_schema) -> str:
        raise LLMProviderError("Simulated live Gemini outage")


def test_offline_evaluation_runner_is_reproducible_and_comparable(tmp_path: Path) -> None:
    leads_p, truth_p = write_dataset(tmp_path / "datasets")
    reports_dir = tmp_path / "reports"

    r1 = run_evaluation(
        mode="offline",
        model_id="offline-deterministic",
        leads_path=leads_p,
        truth_path=truth_p,
        reports_dir=reports_dir,
    )
    r2 = run_evaluation(
        mode="offline",
        model_id="offline-deterministic",
        leads_path=leads_p,
        truth_path=truth_p,
        reports_dir=reports_dir,
    )

    assert r1.dataset_size == 45
    assert r1.successful_requests == 45
    assert r1.failed_requests == 0
    assert r1.dataset_sha256 == r2.dataset_sha256
    assert r1.classification_metrics == r2.classification_metrics
    assert (reports_dir / f"{r1.run_id}.json").exists()
    assert (reports_dir / f"{r1.run_id}.md").exists()

    md = compare_reports([reports_dir / f"{r1.run_id}.json", reports_dir / f"{r2.run_id}.json"])
    assert r1.run_id in md
    assert r2.run_id in md


def test_live_provider_failure_is_never_silently_replaced_with_mock(tmp_path: Path) -> None:
    leads_p, truth_p = write_dataset(tmp_path / "datasets")
    leads, _, _ = load_dataset(leads_p, truth_p)
    service = LeadQualificationService(llm_provider=_AlwaysFailProvider())

    qual, _, err, _ = run_qualification_for_lead(
        lead=leads[0].canonical_lead,
        service=service,
        offline_provider=None,
    )
    assert qual is None
    assert err is not None and "LLMProviderError" in err
