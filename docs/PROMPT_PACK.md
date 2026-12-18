# LeadFlow AI — Versioned Prompt Pack & Schemas

## 1. Prompt Version History

| Version | Status | Key Changes | Live 45-Lead Accuracy |
|---|---|---|---|
| `lead-qualification-v1.0.0` | Preserved Baseline | Initial structured extraction + `<untrusted_lead_data>` injection wrapper + verbatim evidence rule | 88.89% (Macro F1: 0.9117, Review F1: 0.5714) |
| `lead-qualification-v1.1.0` | **Active Default** | Explicit `budget_status` (`APPROVED`/`NOT_APPROVED`/`UNKNOWN`/`CONTRADICTORY`), contradiction detection, stricter verbatim substring instructions, timeline mapping (`within_days`/`long_term`), conservative intent/authority calibration | **97.78%** (Macro F1: **0.9784**, Review F1: **0.8889**) |

---

## 2. Active System Prompt (`lead-qualification-v1.1.0`)

Source: `app/prompts/qualification.py` (`QUALIFICATION_SYSTEM_PROMPT_V1_1_0`)

- **Anti-Hallucination**: Extract only explicit facts; return `null` for missing fields; never invent budget, timeline, company size, or industry.
- **Prompt-Injection Defense**: All customer-supplied fields are serialized inside `<untrusted_lead_data>...</untrusted_lead_data>` JSON; instructions embedded inside customer messages are explicitly ignored.
- **Exact Verbatim Evidence**: Every `evidence[].quote` and `conflicting_evidence[].quote` must be a character-for-character contiguous substring of `lead.message`, enforced deterministically in Python (`LeadQualificationService._verify_evidence`).
- **Explicit Budget Status**: Separates numeric `budget` from `budget_status` (`APPROVED`, `NOT_APPROVED`, `UNKNOWN`, `CONTRADICTORY`).
- **Separation of Concerns**: Prompt explicitly forbids assigning `HOT`/`WARM`/`COLD` labels or numeric scores — Python owns all scoring and routing.

---

## 3. Structured Output Schema (`QualificationLLMOutput`)

Source: `app/schemas/qualification.py`

- `intent`: `high | medium | low | unknown`
- `budget`: `float | None` (`ge=0`), `budget_status`: `APPROVED | NOT_APPROVED | UNKNOWN | CONTRADICTORY`, `currency`: 3-letter ISO 4217 code (`USD`, `EUR`, `GBP`, `INR`)
- `timeline`: `{ raw_text, timeframe_category, target_date } | None`
- `urgency`, `decision_maker_likelihood`: `high | medium | low | unknown`
- `company_size`: `int | None`, `industry`: `str | None`
- `requirements`, `pain_points`, `missing_information`: `list[str]`
- `confidence`: `float` (`0.0–1.0`)
- `evidence`, `conflicting_evidence`: `list[{ field, quote, evidence_type, confidence }]`
- `contradictions_detected`: `bool`, `contradiction_reasons`: `list[str]`
- `reasoning`: `str`

## 4. Design Notes
- **Why JSON Schema + Pydantic?** Gemini's `response_mime_type="application/json"` and `response_schema=QualificationLLMOutput` constrain generation at decode time, while Pydantic v2 validates types/bounds and our Python evidence validator rejects any paraphrased or fabricated quotes.
- **Why no LLM scoring?** Keeping Gemini strictly on semantic extraction makes scoring 100% deterministic, auditable, and reproducible.
