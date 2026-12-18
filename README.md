# LeadFlow AI — Agentic Lead Automation CRM

End-to-end agentic lead automation platform (**Capture → Qualify → Store → Score → Act**) with a live **React + TypeScript CRM Dashboard**, **FastAPI** backend, **Gemini (`gemini-3.1-flash-lite`)** structured qualification, and **Supabase PostgreSQL** persistence.

- **Live CRM Dashboard (Vercel)**: https://ai-leadflow-crm.vercel.app
- **Live FastAPI Backend & Swagger Docs (Render)**: https://ai-leadflow-crm.onrender.com/docs

---

## Architecture & Submission Deliverables

| Deliverable | Location |
|---|---|
| **Workflow Diagram** | [docs/WORKFLOW_DIAGRAM.md](docs/WORKFLOW_DIAGRAM.md) |
| **Versioned Prompt Pack (`v1.0.0` & `v1.1.0`)** | [docs/PROMPT_PACK.md](docs/PROMPT_PACK.md) |
| **One-Page Scoring Rubric** | [docs/SCORING_ENGINE.md](docs/SCORING_ENGINE.md) |
| **Evaluation Report (45 Live Leads)** | [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) & [eval/README.md](eval/README.md) |
| **Action & Routing Engine** | [docs/ACTION_ROUTING_ENGINE.md](docs/ACTION_ROUTING_ENGINE.md) |
| **CRM Dashboard Guide** | [docs/DASHBOARD.md](docs/DASHBOARD.md) |
| **Mini PRD** | [docs/MINI_PRD.md](docs/MINI_PRD.md) |
| **Engineering Reflection** | [docs/REFLECTION.md](docs/REFLECTION.md) |

---

## Key Highlights & Verified Results

- **95 / 95 Automated Tests Passing** (`pytest` covering Steps 1–7 + Evaluation Suite).
- **45-Lead Live Gemini Evaluation (`gemini-3.1-flash-lite`, `lead-qualification-v1.1.0`)**:
  - **97.78%** End-to-End Accuracy (up from 88.89% baseline `v1.0.0`)
  - **0.9784** Macro F1 | **1.0000** HOT-Lead Recall | **0.8889** Review-Required F1
  - **0 / 4** Prompt-Injection Vulnerabilities | **0 / 45** API failures
- **Database-Enforced State Machine**: PostgreSQL triggers + `SECURITY DEFINER` RPC (`transition_lead_action`) enforce `PENDING_APPROVAL → APPROVED → EXECUTING → EXECUTED` with RLS and append-only audit trails (`lead_action_transitions` + `lead_events`).

---

## Local Setup & Run

```powershell
# 1. Backend (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env   # Fill in SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, GEMINI_API_KEY
.\.venv\Scripts\uvicorn.exe app.main:app --reload

# 2. Frontend (Node 20+)
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` (CRM Dashboard) and `http://127.0.0.1:8000/docs` (Swagger UI).

## Running Tests & Evaluation

```powershell
# Full backend + evaluation test suite (95 tests)
.\.venv\Scripts\python.exe -m pytest

# Offline deterministic evaluation (zero API cost)
.\.venv\Scripts\python.exe -m eval.runners.run_evaluation --mode offline

# Live Gemini evaluation (45 leads)
.\.venv\Scripts\python.exe -m eval.runners.run_evaluation --mode live --prompt-version lead-qualification-v1.1.0
```

## Key Assumptions & AI Assistant Disclosure
- **Assumptions**: Simulated Instagram webhooks (no Meta Business API approval required), draft-only email execution (`email_sent=False`), neutral `10/20` business-fit score when no ICP profile is configured, and dev-only reviewer header (`X-Dev-Actor-Id`, blocked with `401` in `APP_ENV=production`).
- **AI Coding Assistant Disclosure**: Built with **Antigravity** (AI coding assistant) for scaffolding, test generation, and iterative refactoring; all architecture decisions, SQL hardening, evaluation audits, and live verifications were reviewed and validated end-to-end.
