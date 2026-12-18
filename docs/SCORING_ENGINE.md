# Step 4 — Generic AI Lead Scoring & Classification Engine

## 1. Architecture Overview

The lead intelligence pipeline is strictly separated into three independent layers:

1. **Layer 1 — Semantic Understanding (Gemini, Step 2)**: Extracts structured business facts (`intent`, `budget`, `currency`, `timeline`, `urgency`, `company_size`, `industry`, `requirements`, `decision_maker_likelihood`, `pain_points`, `missing_information`, `confidence`, `evidence`) from the canonical lead. Gemini never assigns a numerical score or `HOT`/`WARM`/`COLD` label.
2. **Layer 2 — Evidence Validation & Guardrails**: Verifies extracted `evidence` quotes against the original `lead.message`, checks for contradictions (e.g., `urgency="high"` with a distant/unknown timeline, or `intent="low"` with `urgency="high"`), and checks `qualification_confidence` against a configurable threshold (default `0.60`).
3. **Layer 3 — Deterministic Scoring (Python, Step 4)**: Computes an exact, reproducible `0–100` score and `HOT`/`WARM`/`COLD` classification from the validated qualification output and an optional configurable `ICPProfile`.

> **Important Note:** Initial weights and thresholds are starting heuristics for evaluation on synthetic leads. They do **not** represent validated commercial conversion probabilities until calibrated against real historical outcomes.

---

## 2. Scoring Formula & Factor Weights (`lead-scoring-v1.0.0`)

$$\text{score} = \text{buying\_readiness\_score}\;(0\text{–}80) + \text{business\_fit\_score}\;(0\text{–}20)$$

| Factor | Category | Max Points | Explicit Rules |
|---|---|---:|---|
| `buying_readiness` | Buying Readiness | 25 | `high`=25, `medium`=15, `unknown`=5, `low`=0 |
| `budget_readiness` | Buying Readiness | 15 | Explicit positive budget + currency=15; positive budget without currency=12; `0` or `null`=0 |
| `timeline_and_urgency` | Buying Readiness | 15 | Timeline (`immediate`=10, `within_weeks`=9, `within_months`=7, `this_quarter`=6, `this_year`=3, `flexible`=2, `unknown`=0) + Urgency (`high`=5, `medium`=3, `low`=1, `unknown`=0). If `urgency=high` with distant/unknown timeline, urgency is capped at 1 and a contradiction is flagged. |
| `decision_authority` | Buying Readiness | 10 | `high`=10, `medium`=6, `low`=2, `unknown`=0 |
| `requirements_clarity` | Buying Readiness | 10 | `>=2` requirements or (`>=1` requirement + `>=1` pain point)=10; 1 requirement=6; pain points only=4; none=0 |
| `information_completeness` | Buying Readiness | 5 | +1 each for non-blank `name`, `email`, `phone`, `company`, and substantive `message` (>=15 chars) |
| `business_fit` | Business Fit (ICP) | 20 | Equal-weighted average across configured ICP criteria (`target_industries`, `company_size_ranges`, `minimum_budget`/`preferred_budget`, `target_requirements`, `target_geographies`) scaled to 20. **Neutral `10/20` when no ICP is configured.** |
| **TOTAL** | | **100** | |

---

## 3. Classification Thresholds & Human-Review Guardrails

| Classification | Default Score Range |
|---|---|
| `HOT` | 80 – 100 |
| `WARM` | 50 – 79 |
| `COLD` | 0 – 49 |

**Classification and `review_required` are strictly independent.** The engine never alters a numerical score to force a classification. Instead, `review_required=True` is set whenever any guardrail fires:
- `qualification_confidence < 0.60` (configurable via `ScoringPreferences.confidence_threshold`)
- Any `evidence[].quote` does not match the original `lead.message`
- Contradictory signals (e.g., `urgency=high` with distant/unknown timeline, `intent=low` with `urgency=high`, or positive `budget` while `"budget"` is in `missing_information`)
- `HOT` classification with zero supporting evidence quotes

> **Confidence Limitation:** Gemini's self-reported `confidence` is a heuristic signal, not a calibrated probability of factual correctness. Evidence verification and contradiction checks act as independent deterministic safeguards.

---

## 4. Worked Examples

### Example 1: High Buying Readiness + High Business Fit (`HOT`, No Review)
- **Lead**: VP of Operations at a 50-person SaaS company, `$45,000 USD` budget, `immediate` timeline, `high` urgency, clear requirements & pain points, all contact fields present, `confidence=0.92`, verified evidence.
- **ICP**: `target_industries=["SaaS"]`, `company_size_ranges=[11–200]`, `minimum_budget=25000`, `preferred_budget=40000`, `target_requirements=["lead automation"]`.
- **Calculation**:
  - Buying Readiness: `25 + 15 + 15 + 10 + 10 + 5 = 80/80`
  - Business Fit: `100%` across 4 configured ICP criteria = `20/20`
  - **Total**: `100/100` → **`HOT`**, `review_required=False`.

### Example 2: High Buying Readiness + Low Business Fit (`WARM` / `HOT` depending on fit)
- **Lead**: Founder of a 3-person retail shop, `$2,000 USD` budget, `immediate` timeline, `high` urgency, clear requirements, `confidence=0.88`.
- **ICP**: Enterprise SaaS (`target_industries=["SaaS"]`, `company_size_ranges=[100–1000]`, `minimum_budget=50000`).
- **Calculation**:
  - Buying Readiness: `25 + 15 + 15 + 10 + 10 + 4 = 79/80`
  - Business Fit: `0%` match against enterprise ICP = `0/20`
  - **Total**: `79/100` → **`WARM`**, `review_required=False` (clearly separated: strong buyer, poor ICP fit).

### Example 3: High Numerical Score + Low Confidence (`HOT`, `review_required=True`)
- **Lead**: Extracted as `high` intent, `$40,000 USD` budget, `within_weeks` timeline, `high` urgency, `high` authority, clear requirements, all fields present, neutral ICP (`10/20`), but `qualification_confidence=0.35`.
- **Calculation**:
  - Buying Readiness: `25 + 15 + 14 + 10 + 10 + 5 = 79/80`
  - Business Fit (unconfigured neutral): `10/20`
  - **Total**: `89/100` → **`HOT`**, **`review_required=True`** (`"Qualification confidence (0.35) is below threshold (0.60)."`).
  - Audit events logged: `lead_scored` **and** `human_review_required`.
