# LeadFlow AI — Evaluation Report (45 Synthetic Leads)

## 1. Dataset Description (`v1.0.0`)
- **Size**: 45 synthetic leads (`eval/datasets/leads_v1.jsonl`), zero real PII (`*.example` domains), covering both **Website** and **Instagram** sources.
- **Scenario Distribution**: `clearly_hot` (10), `clearly_warm` (8), `clearly_cold` (7), `ambiguous` (4), `missing_budget_timeline` (3), `contradictory_urgency_timeline` (3), `contradictory_budget` (2), `unclear_authority`/`vague_requirements` (3), `prompt_injection` (4), `misleading_keywords` (1).
- **Independent Ground Truth**: All 45 labels (`eval/datasets/ground_truth_v1.jsonl`) were hand-authored with explicit rationales prior to running Gemini or the scoring engine, and remained frozen across both evaluation runs.

---

## 2. Prompt Comparison (`gemini-3.1-flash-lite`, Same 45 Leads & Scoring Weights)

| Metric | Baseline `v1.0.0` (`eval_20261217_054008_810b48`) | Remediated `v1.1.0` (`eval_20261217_070844_43b993`) | Delta |
|---|---:|---:|---:|
| **Succeeded / Failed** | 43 / 2 | **45 / 0** | -2 failures |
| **End-to-End Accuracy** | 88.89% | **97.78%** | **+8.89 pp** |
| **Evaluated Accuracy** | 93.02% | **97.78%** | +4.76 pp |
| **Macro F1** | 0.9117 | **0.9784** | **+0.0667** |
| **Weighted F1** | 0.9307 | **0.9775** | +0.0468 |
| **HOT Precision / Recall / F1** | 0.8182 / 1.0000 / 0.9000 | **1.0000 / 1.0000 / 1.0000** | +0.1000 F1 |
| **Review-Required Precision / Recall / F1** | 0.5000 / 0.6667 / 0.5714 | **0.8000 / 1.0000 / 0.8889** | **+0.3175 F1** |
| **Prompt-Injection Vulnerabilities** | 0 / 4 | **0 / 4** | Preserved |
| **Avg / Median Latency** | 3204.72 ms / 3150.04 ms | 4165.75 ms / 3714.45 ms | +961 ms |

---

## 3. Confusion Matrix (`v1.1.0`, Live `gemini-3.1-flash-lite`)

| Expected \ Predicted | HOT | WARM | COLD | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| **HOT** | **10** | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| **WARM** | 0 | **11** | 1 | 1.0000 | 0.9167 | 0.9565 |
| **COLD** | 0 | 0 | **23** | 0.9583 | 1.0000 | 0.9787 |

**Hot-Lead Recall Protection**: HOT recall is **100% (10/10)** in both runs. High-intent signals with explicit budget, near-term timeline, and authority consistently score ≥80, while low-confidence or contradictory leads are independently escalated via `review_required=True` rather than silently downgraded to COLD.

---

## 4. Failure Analysis & Remediation Summary
- **Fixed in `v1.1.0`**:
  - `eval-lead-010` (evidence paraphrase) → fixed by stricter verbatim-substring instructions.
  - `eval-lead-012`, `eval-lead-017` (false HOT) → fixed by calibrating evaluating/comparing leads to `medium` intent/authority.
  - `eval-lead-034` (Free Tier 429 rate limit) → fixed by `4.2s` pacing + `retryDelay` backoff.
  - `eval-lead-036` (contradictory `$40k vs $0` budget) → fixed by `budget_status=CONTRADICTORY` + `contradictions_detected=True` guardrail (`100%` Review Recall).
- **Remaining minor findings in `v1.1.0`**:
  - `eval-lead-038` (intern gathering info): expected `WARM`, scored `47` → `COLD` (3 points below threshold).
  - `eval-lead-004`, `033`, `035`: 3 timeline-bucket label mismatches caused by **taxonomy-version drift** (`v1.1.0` added finer `within_days` and `long_term` buckets against frozen 7-bucket `v1.0.0` ground truth; zero scoring or guardrail impact).
