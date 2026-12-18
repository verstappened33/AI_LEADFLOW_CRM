# Agentic Lead Automation System — Step 1: Lead Intake & Normalization

Modular FastAPI backend for ingesting, validating, normalizing, and deduplicating leads from simulated Instagram webhooks and website forms.

> **Scope (Step 1 only):** Lead Intake & Normalization. AI qualification, lead scoring, Supabase integration, and frontend are intentionally excluded at this stage.

## Tech Stack

- **Python 3.11+** (tested on Python 3.13)
- **FastAPI** + **Pydantic v2**
- **Pytest** + **HTTPX**
- **In-memory repository** behind an abstract `LeadRepository` interface (ready for Supabase in a later stage)

## Endpoints

- `POST /api/v1/leads/instagram` — Ingest simulated Instagram webhook-style lead payload (Step 1)
- `POST /api/v1/leads/website` — Ingest website form lead payload (Step 1)
- `POST /api/v1/leads/{lead_id}/qualify` — AI lead qualification via Gemini (Step 2)
- `POST /api/v1/leads/{lead_id}/score` — Deterministic lead scoring & ICP classification (Step 4)
- `POST /api/v1/leads/{lead_id}/recommend-action` — Deterministic action recommendation (Step 5)
- `GET /api/v1/leads/{lead_id}/actions` — List actions for a lead (Step 5)
- `GET /api/v1/actions/pending` — List pending approval actions (Step 5)
- `GET /api/v1/actions/{action_id}` — Action details & transition history (Step 5)
- `POST /api/v1/actions/{action_id}/approve` — Approve pending action (Step 5)
- `POST /api/v1/actions/{action_id}/reject` — Reject pending action (Step 5)
- `POST /api/v1/actions/{action_id}/execute` — Atomically execute approved action via adapter (Step 5)
- `GET /health` — Health check
- `GET /docs` — Swagger UI interactive API documentation

## Local Setup & Run

```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Run the API server
uvicorn app.main:app --reload
```

Open Swagger UI at: `http://127.0.0.1:8000/docs`

## Running Tests

```powershell
# Backend + Evaluation tests
.\.venv\Scripts\python.exe -m pytest

# Frontend TypeScript + Vite production build
cd frontend
npm install
npm run build
```

## CRM Dashboard (`frontend/`)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` while FastAPI is running on `http://127.0.0.1:8000`. See [docs/DASHBOARD.md](docs/DASHBOARD.md) for details.
