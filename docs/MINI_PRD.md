# Mini PRD — LeadFlow AI Lead Automation CRM

## 1. Problem Statement
Small technology-services businesses receive inbound inquiries across Website forms and Instagram DMs/lead ads. Manual triage—reading messages, copying into spreadsheets, and guessing whom to chase—causes slow speed-to-lead, missed high-value prospects, and inconsistent follow-ups.

## 2. Target Users
- **Sales Development Reps (SDRs) / Founders**: Need instant visibility into HOT leads, extracted context, and ready-to-approve follow-up actions.
- **RevOps / Operations Managers**: Need configurable Ideal Customer Profiles (ICPs), auditability, and human-review queues for ambiguous or contradictory inquiries.

## 3. Automated vs. Human-in-the-Loop Boundaries

| Stage | Automated | Human-in-the-Loop |
|---|---|---|
| **Capture & Normalize** | Webhook ingestion, Pydantic validation, email/phone normalization, exact dedup | Reviewing flagged `possible_matches` (never auto-merged) |
| **AI Qualification** | Gemini structured extraction + deterministic verbatim evidence check | Reviewing leads flagged with `contradictions_detected` or `confidence < 0.60` |
| **Scoring & Classification** | Deterministic 0–100 score (`Buying Readiness 0–80` + `Business Fit 0–20`) | Tuning ICP profiles & weights over time |
| **Action & Execution** | Deterministic recommendation (`PRIORITY_FOLLOW_UP`, `NURTURE_FOLLOW_UP`, `LOW_PRIORITY_NURTURE`, `HUMAN_REVIEW`) | **Mandatory approval gate** before any action executes; emails remain draft-only until live sending is explicitly enabled |

## 4. Success Metrics
- **Speed-to-Lead**: Reduce time from inquiry receipt to qualified & scored CRM record from hours to **< 10 seconds**.
- **Hot-Lead Capture Rate (HOT Recall)**: **≥ 95%** (currently **100%** on 45-lead live evaluation).
- **Handover Acceptance Rate**: **≥ 85%** of recommended actions approved without rejection in Action Centre.
- **Safety / Guardrail Rate**: **0%** prompt-injection escalations and **0%** unapproved external messages sent.

## 5. Key Risks & Mitigations
- **LLM Hallucination / Paraphrasing**: Mitigated by strict JSON schema + deterministic verbatim substring verification against `lead.message`.
- **Prompt Injection**: Mitigated by `<untrusted_lead_data>` isolation and Python-owned scoring/routing (LLM cannot set scores or trigger actions).
- **Duplicate / Concurrent Execution**: Mitigated by PostgreSQL `UNIQUE` constraints (`(source, external_id)`, `idempotency_key`) and atomic `SECURITY DEFINER` RPC `transition_lead_action()`.
- **Unauthenticated Approvals**: Current build uses a dev-only `X-Dev-Actor-Id` header (blocked with `401` when `APP_ENV=production`); production rollout requires Supabase Auth / OAuth JWT verification.
