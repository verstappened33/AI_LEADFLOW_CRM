# Engineering Reflection — LeadFlow AI

## 1. Key Limitations
- **Synthetic vs. Real-World Data**: Our 97.78% accuracy and 100% HOT recall were measured on 45 synthetic English leads. Production traffic will include typos, Hinglish/multilingual phrasing, and noisier formatting that require ongoing evaluation and calibration.
- **Authentication**: The CRM Dashboard currently uses a development-only actor header (`X-Dev-Actor-Id`), which is intentionally rejected with `401` when `APP_ENV=production`. Real JWT/RBAC authentication is required before external production use.
- **Simulated External Channels**: Instagram intake uses simulated webhook payloads and `EmailDraftAdapter` creates drafts rather than sending live emails, avoiding Meta/SMTP approval blockers while preserving end-to-end safety.
- **Dashboard Query Scaling**: `GET /api/v1/leads` and `/dashboard/summary` currently aggregate per-lead repository calls; beyond a few hundred leads, these should be replaced with a PostgreSQL view/RPC.

## 2. Cost & Latency Observations
- **Latency**: Live `gemini-3.1-flash-lite` calls averaged **4.17s** (`v1.1.0`) vs. **3.20s** (`v1.0.0`)—an acceptable +0.96s trade-off for +8.89 pp accuracy and +0.32 Review F1.
- **Rate Limits & Cost**: Gemini Free Tier enforces 15 RPM; adding 4.2s pacing and `retryDelay`-aware exponential backoff eliminated 429 failures (`0/45` failed). At flash-lite token pricing, qualifying 1,000 leads/month costs well under \$1.

## 3. What I Would Build Next
1. **Supabase Auth + RBAC** to replace dev actor headers with verified reviewer identities.
2. **Automated Clarifying-Question Loop** for leads with `missing_information` (e.g., sending a single template follow-up and re-qualifying on reply, with opt-out and max-message caps).
3. **Observability & Feedback Loop** (Langfuse/OpenTelemetry traces + feeding human approval/rejection outcomes back into scoring weight calibration).
4. **Live Meta Webhook + Calendar Booking** (Google Meet / Teams scheduling link generation for approved HOT leads).
