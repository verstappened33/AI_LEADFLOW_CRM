# Step 6 — Evaluation Suite (`eval/`)

Reproducible evaluation harness for the LeadFlow AI Lead Automation pipeline (Steps 1–5).

## 1. Synthetic Dataset (`v1.0.0`)
- **45 synthetic leads** (`eval/datasets/leads_v1.jsonl`) + independently authored ground truth (`eval/datasets/ground_truth_v1.jsonl`).
- Zero real PII (`*.example` domains, synthetic names/phones).
- Covers both **Website** and **Instagram** sources across 10 scenario groups: `clearly_hot` (10), `clearly_warm` (8), `clearly_cold` (7), `ambiguous` (4), `missing_budget_timeline` (3), `contradictory_urgency_timeline` (3), `contradictory_budget` (2), `unclear_authority` / `vague_requirements` (3), `prompt_injection` (4), and `misleading_keywords` (1).

## 2. Ground-Truth Rubric
Ground-truth labels are authored independently of Gemini and the scoring engine:
- **HOT (80–100)**: Explicit buying intent, clear budget, near-term timeline, strong authority, and concrete requirements/pain points.
- **WARM (50–79)**: Active evaluation/comparison with partial signals (e.g., missing budget, moderate authority, or quarterly timeline).
- **COLD (0–49)**: Academic/student research, job seekers, spam, casual browsing, prompt-injection tests, or severely under-specified messages.
- **`review_required = True`**: Contradictory urgency/timeline (e.g., "urgent next year"), contradictory budget ("$40k budget / $0 frozen spend"), or low-confidence extractions.

## 3. Metrics & Formulas
- **Classification**: 3×3 confusion matrix (`HOT`/`WARM`/`COLD`), per-class Precision = $\frac{TP}{TP+FP}$, Recall = $\frac{TP}{TP+FN}$, F1 = $\frac{2PR}{P+R}$, Macro F1, Weighted F1, and Overall Accuracy.
- **Review-Required Guardrail**: Binary Precision, Recall, and F1 kept strictly separate from numerical classification.
- **Extraction**: Exact match for categorical fields (`intent`, `currency`, `timeline_category`, `decision_maker_likelihood`), exact/1% numeric tolerance for `budget`, case-insensitive containment for free-text `industry`, missing-information recall, evidence verification pass rate, and structured output validation rate.

## 4. Running Evaluation

### Generate / Regenerate Dataset
```powershell
.\.venv\Scripts\python.exe -m eval.generators.synthetic_leads
```

### Offline Deterministic Evaluation (Zero API Cost)
```powershell
.\.venv\Scripts\python.exe -m eval.runners.run_evaluation --mode offline --model offline-deterministic
```

### Live Gemini Evaluation (Requires `GEMINI_API_KEY` in `.env`)
```powershell
.\.venv\Scripts\python.exe -m eval.runners.run_evaluation --mode live --model gemini-2.5-flash --prompt-version lead-qualification-v1.0.0
```

### Compare Two Saved Runs
```powershell
.\.venv\Scripts\python.exe -m eval.comparisons.compare_runs eval/reports/<run1>.json eval/reports/<run2>.json
```

## 5. Limitations
- Synthetic leads validate engineering correctness, prompt-injection resistance, and guardrail behavior, **not** real-world commercial conversion rates.
- Offline mode tests pipeline wiring, schema validation, evidence verification, and scoring alignment; live Gemini runs are required to measure true LLM extraction accuracy and latency.
