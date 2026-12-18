# Step 7 — CRM Dashboard (`frontend/`)

## Architecture
- **Frontend**: React 18 + TypeScript + Vite + Tailwind CSS + React Router + TanStack Query + Recharts + Lucide React.
- **API-Only Boundary**: The browser communicates **exclusively** with the FastAPI backend (`VITE_API_BASE_URL`, default `http://127.0.0.1:8000`). No Supabase keys or Gemini API keys exist anywhere in `frontend/`.
- **Authentication Limitation**: Human approvals/rejections/executions send the backend's development-only `X-Dev-Actor-Id` header (`VITE_DEV_ACTOR_ID`). When `APP_ENV=production`, the backend rejects dev headers with `401 Unauthorized` until a real auth provider (JWT/OAuth) is integrated.

## Routes
- `/dashboard` — Overview KPIs, classification/source/trend/funnel charts, and recent activity feed.
- `/leads` — Searchable, filterable, sortable, paginated leads table + New Lead intake modal.
- `/leads/:leadId` — Full lead lifecycle: original message, AI qualification, explicit vs inferred evidence, deterministic score breakdown, action transition history, and one-click Qualify / Score / Recommend Action.
- `/actions` — Pending Approvals (Approve / Reject with mandatory reason) and Action History (Execute approved actions via draft-only / simulated adapters).

## Running Both Servers Locally

```powershell
# Terminal 1 — FastAPI Backend (from D:\prewise-research)
.\.venv\Scripts\uvicorn.exe app.main:app --reload

# Terminal 2 — React CRM Dashboard (from D:\prewise-research\frontend)
npm install
npm run dev
```

Open **`http://127.0.0.1:5173`** in your browser.
