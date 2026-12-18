# Step 5 — Action & Routing Automation Engine

## 1. Architecture
- **Scoring determines priority (Step 4).**
- **Deterministic Routing determines the recommended action (`action-routing-v1.0.0`).** No LLM decides routing or execution.
- **Human Approval controls execution.** Every generated action starts in `PENDING_APPROVAL`.
- **Execution Adapters** run only after an atomic `APPROVED → EXECUTING` claim and never send live external emails.

## 2. Deterministic Recommendation Rules (`action-routing-v1.0.0`)

| Classification | `review_required` | Recommended Action | Priority | Channel |
|---|---|---|---|---|
| `HOT` | `False` | `PRIORITY_FOLLOW_UP` | `high` | `crm` |
| `WARM` | `False` | `NURTURE_FOLLOW_UP` | `medium` | `email` (draft only) |
| `COLD` | `False` | `LOW_PRIORITY_NURTURE` | `low` | `manual` |
| Any (`HOT`/`WARM`/`COLD`) | `True` | `HUMAN_REVIEW` | Matches tier | `manual` |

## 3. Action State Machine

Allowed transitions only:
- `PENDING_APPROVAL → APPROVED | REJECTED | CANCELLED`
- `APPROVED → EXECUTING | CANCELLED`
- `EXECUTING → EXECUTED | FAILED | EXECUTION_UNKNOWN`

Terminal states (`REJECTED`, `EXECUTED`, `FAILED`, `EXECUTION_UNKNOWN`, `CANCELLED`) cannot transition further. `EXECUTION_UNKNOWN` (e.g., adapter timeout) is never blindly retried.

## 4. API Endpoints
- `POST /api/v1/leads/{lead_id}/recommend-action` — Idempotent deterministic recommendation
- `GET /api/v1/leads/{lead_id}/actions` — List actions for a lead
- `GET /api/v1/actions/pending` — List pending approval actions
- `GET /api/v1/actions/{action_id}` — Action details + append-only transition history
- `POST /api/v1/actions/{action_id}/approve` — Approve `PENDING_APPROVAL` action
- `POST /api/v1/actions/{action_id}/reject` — Reject `PENDING_APPROVAL` action (reason required)
- `POST /api/v1/actions/{action_id}/execute` — Atomically claim (`APPROVED → EXECUTING`) and execute via adapter

## 5. Execution Adapters
- `ManualFollowUpAdapter`: Records a follow-up task (`external_message_sent=False`).
- `CRMTaskAdapter`: Creates a simulated CRM task (`simulated_crm=True`).
- `EmailDraftAdapter`: Generates an email draft only (`draft_only=True`, `email_sent=False`).

## 6. Concurrency, Idempotency & Audit Trail
- **Idempotency**: `idempotency_key = recommend:{lead_id}:{score_id}:{rule_version}` has a `UNIQUE` database constraint. Repeated calls replay the existing action without creating duplicates.
- **Atomic transitions**: `SupabaseLeadRepository.transition_action` invokes the PostgreSQL RPC `public.transition_lead_action(...)` which conditionally updates `WHERE id = p_action_id AND status = p_expected_from_status` and inserts into `lead_action_transitions` and `lead_events` in one transaction.
- **Audit events**: `action_recommended`, `action_approved`, `action_rejected`, `action_execution_started`, `action_executed`, `action_execution_failed`, `action_execution_unknown`, `action_cancelled`.

## 7. Security Limitations
- No production identity provider (JWT/OAuth) is wired yet. `app/api/auth.py` provides an isolated dev-only actor (`dev:<id>`) that **rejects requests with `401 Unauthorized` when `APP_ENV=production`**.
- RLS is enabled on `lead_actions` and `lead_action_transitions` with backend-only `service_role` grants.
