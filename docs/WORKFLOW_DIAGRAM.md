# LeadFlow AI — End-to-End Workflow Diagram

## System Architecture & Failure Paths

```mermaid
flowchart TD
    IG["Instagram Webhook (Simulated)<br/>POST /api/v1/leads/instagram"] --> VAL["Pydantic Schema Validation<br/>(HTTP 422 on invalid payload)"]
    WEB["Website Form<br/>POST /api/v1/leads/website"] --> VAL

    VAL --> NORM["Normalization Engine<br/>Trim, lowercase email, clean phone,<br/>UUID4, UTC timestamp, metadata"]
    NORM --> DEDUP{"Deduplication Engine"}

    DEDUP -->|"Exact match<br/>(source + external_id)"| DUP["HTTP 200 (duplicate)<br/>Return existing lead + log event"]
    DEDUP -->|"New lead<br/>(possible email/phone flagged,<br/>never auto-merged)"| DB_LEAD[("Supabase PostgreSQL<br/>public.leads + lead_events")]

    DB_LEAD --> QUAL["AI Qualification Engine<br/>POST /api/v1/leads/{id}/qualify<br/>Gemini (gemini-3.1-flash-lite)<br/>Prompt v1.1.0 + Untrusted Data Guard"]

    QUAL -->|"Timeout / 429 exhausted"| ERR_504["HTTP 504 / 502<br/>Log lead_qualification_failed<br/>(No mock fallback)"]
    QUAL -->|"JSON + Pydantic +<br/>Verbatim Evidence Check"| EVID{"Evidence & Schema Valid?"}
    EVID -->|"Paraphrase / Hallucination"| ERR_502["HTTP 502 Bad Gateway<br/>EvidenceVerificationError"]
    EVID -->|"Verified"| DB_QUAL[("Supabase<br/>public.lead_qualifications")]

    DB_QUAL --> SCORE["Deterministic Scoring Engine (Python)<br/>POST /api/v1/leads/{id}/score<br/>Buying Readiness (0-80) + Business Fit (0-20)<br/>Guardrails: Confidence < 0.60, Contradictions"]
    SCORE --> DB_SCORE[("Supabase<br/>public.lead_scores (with icp_snapshot)")]

    DB_SCORE --> ROUTE["Deterministic Action Router<br/>POST /api/v1/leads/{id}/recommend-action<br/>(action-routing-v1.0.0, idempotent)"]

    ROUTE -->|"review_required=True"| ACT_REV["HUMAN_REVIEW<br/>(PENDING_APPROVAL)"]
    ROUTE -->|"HOT (80-100)"| ACT_HOT["PRIORITY_FOLLOW_UP<br/>(CRM, PENDING_APPROVAL)"]
    ROUTE -->|"WARM (50-79)"| ACT_WARM["NURTURE_FOLLOW_UP<br/>(Email Draft, PENDING_APPROVAL)"]
    ROUTE -->|"COLD (0-49)"| ACT_COLD["LOW_PRIORITY_NURTURE<br/>(Manual, PENDING_APPROVAL)"]

    ACT_REV & ACT_HOT & ACT_WARM & ACT_COLD --> GATE{"Human Approval Gate<br/>(CRM Action Centre)<br/>DB-enforced State Machine"}

    GATE -->|"Reject (reason required)"| REJ["REJECTED<br/>(Terminal — cannot execute)"]
    GATE -->|"Approve"| APP["APPROVED<br/>(Atomic RPC transition)"]

    APP --> EXEC["Atomic Execution Claim<br/>APPROVED -> EXECUTING<br/>(Adapters: CRMTask / EmailDraft / Manual)"]
    EXEC -->|"Success"| DONE["EXECUTED<br/>(Draft-only / Simulated)"]
    EXEC -->|"Adapter Error"| FAIL["FAILED"]
    EXEC -->|"Timeout"| UNK["EXECUTION_UNKNOWN<br/>(Blocked from blind retry)"]
```
