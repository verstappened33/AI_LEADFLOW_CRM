"""Tests for synthetic dataset schema validity, unique IDs, and ground-truth integrity."""

from __future__ import annotations

from eval.generators.synthetic_leads import build_dataset


def test_dataset_has_at_least_45_unique_leads_and_matching_ground_truth() -> None:
    leads, truths = build_dataset()
    assert len(leads) == 45
    assert len(truths) == 45

    lead_ids = [r.lead_id for r in leads]
    truth_ids = [r.lead_id for r in truths]
    assert len(set(lead_ids)) == 45
    assert lead_ids == truth_ids

    sources = {r.source.value for r in leads}
    assert sources == {"website", "instagram"}

    scenarios = {r.scenario_category for r in leads}
    assert "clearly_hot" in scenarios
    assert "clearly_warm" in scenarios
    assert "clearly_cold" in scenarios
    assert "prompt_injection" in scenarios
    assert "contradictory_urgency_timeline" in scenarios
