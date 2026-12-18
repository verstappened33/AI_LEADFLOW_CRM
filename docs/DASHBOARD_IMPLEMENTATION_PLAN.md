# Step 7 — CRM Dashboard Implementation Plan

## 1. Existing Backend API Endpoints (Steps 1–5)

| Method | Endpoint | Purpose | Reused by Dashboard? |
|---|---|---|---|
| `GET` | `/health` | Health check | Yes (status indicator) |
| `POST` | `/api/v1/leads/instagram` | Ingest simulated Instagram lead | Yes (optional quick intake) |
| `POST` | `/api/v1/leads/website` | Ingest website form lead | Yes (optional quick intake) |
| `POST` | `/api/v1/leads/{lead_id}/qualify` | Run Gemini AI qualification | Yes (Lead Detail action) |
| `POST` | `/api/v1/leads/{lead_id}/score` | Run deterministic scoring engine | Yes (Lead Detail action) |
| `POST` | `/api/v1/leads/{lead_id}/recommend-action` | Generate deterministic action recommendation | Yes (Lead Detail action) |
| `GET` | `/api/v1/leads/{lead_id}/actions` | List actions for a lead | Yes |
| `GET` | `/api/v1/actions/pending` | List `PENDING_APPROVAL` actions | Yes (Action Centre) |
| `GET` | `/api/v1/actions/{action_id}` | Action detail + transition history | Yes (Action Centre) |
| `POST` | `/api/v1/actions/{action_id}/approve` | Approve pending action | Yes (Action Centre) |
| `POST` | `/api/v1/actions/{action_id}/reject` | Reject pending action (reason required) | Yes (Action Centre) |
| `POST` | `/api/v1/actions/{action_id}/execute` | Atomically execute approved action | Yes (Action Centre) |

## 2. Minimal New Read-Only Backend Endpoints Required

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/leads` | List, search (`q`), filter (`classification`, `source`, `review_required`, `date_from`, `date_to`), sort, and paginate leads with latest score/confidence/review status |
| `GET` | `/api/v1/leads/{lead_id}` | Complete lead lifecycle: canonical lead, qualification history, score history, actions with transitions, and audit events |
| `GET` | `/api/v1/dashboard/summary` | Aggregate KPIs, HOT/WARM/COLD distribution, source breakdown, daily intake trend, and qualification/action funnel |
| `GET` | `/api/v1/dashboard/activity` | Recent activity feed (leads, qualifications, scores, action decisions/executions) |
| `GET` | `/api/v1/actions` | List all actions (optional `status` filter) for Action Centre history |

## 3. Proposed Frontend Structure (`frontend/`)

- **Stack**: React 18 + TypeScript + Vite + Tailwind CSS + React Router + TanStack Query + Recharts + Lucide React.
- **Routes**:
  - `/dashboard` — Overview Dashboard (KPIs, Recharts visualizations, recent activity)
  - `/leads` — Lead Management (search, filters, sorting, server-side pagination)
  - `/leads/:leadId` — Lead Detail (original lead, AI qualification, explicit vs inferred evidence, score breakdown, ICP snapshot, action history)
  - `/actions` — Action Centre (Pending Approvals with Approve/Reject/Execute + Action History)

## 4. Security & Authentication Considerations

- Browser communicates **only** with FastAPI (`VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8000`).
- Zero secrets (`SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`) ever placed in frontend code or `VITE_*` env vars.
- CORS restricted to local dev origins (`http://localhost:5173`, `http://127.0.0.1:5173`, configurable via `CORS_ORIGINS`).
- Approval/rejection/execution continue using the backend's dev-only `X-Dev-Actor-Id` header, which is **disabled in production (`APP_ENV=production` → `401 Unauthorized`)**.

## 5. Implementation Sequence

1. Add minimal repository list helpers (`list_all_actions`, `list_recent_events`) and read-only FastAPI endpoints + CORS.
2. Add backend pytest coverage (`tests/test_dashboard_api.py`).
3. Scaffold `frontend/` with Vite + React + TypeScript + Tailwind CSS.
4. Implement typed API client (`frontend/src/services/api.ts`), layout, and all 4 pages.
5. Verify TypeScript/Vite build (`npm run build`), run full backend `pytest`, and document in `docs/DASHBOARD.md` + `README.md`.
