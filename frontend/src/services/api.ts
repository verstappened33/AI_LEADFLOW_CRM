import type {
  ActionListResponse,
  ActionStatus,
  DashboardActivityResponse,
  DashboardSummaryResponse,
  LeadActionRecord,
  LeadClassification,
  LeadDetailResponse,
  LeadSource,
  PaginatedLeadsResponse,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

// Development-only actor header (disabled by backend when APP_ENV=production)
const DEV_ACTOR_ID = import.meta.env.VITE_DEV_ACTOR_ID || "crm_reviewer";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  headers.set("X-Dev-Actor-Id", DEV_ACTOR_ID);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      message =
        data?.detail?.message ||
        data?.message ||
        (typeof data?.detail === "string" ? data.detail : message);
    } catch {
      // Keep fallback message
    }
    throw new ApiError(response.status, message);
  }
  return response.json() as Promise<T>;
}

export const api = {
  getDashboardSummary: () =>
    request<DashboardSummaryResponse>("/api/v1/dashboard/summary"),

  getDashboardActivity: (limit = 15) =>
    request<DashboardActivityResponse>(`/api/v1/dashboard/activity?limit=${limit}`),

  listLeads: (params: {
    q?: string;
    classification?: LeadClassification | "";
    source?: LeadSource | "";
    review_required?: string;
    sort_by?: "created_at" | "score" | "name";
    sort_dir?: "asc" | "desc";
    page?: number;
    page_size?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.classification) sp.set("classification", params.classification);
    if (params.source) sp.set("source", params.source);
    if (params.review_required === "true" || params.review_required === "false") {
      sp.set("review_required", params.review_required);
    }
    if (params.sort_by) sp.set("sort_by", params.sort_by);
    if (params.sort_dir) sp.set("sort_dir", params.sort_dir);
    sp.set("page", String(params.page ?? 1));
    sp.set("page_size", String(params.page_size ?? 15));
    return request<PaginatedLeadsResponse>(`/api/v1/leads?${sp.toString()}`);
  },

  getLeadDetail: (leadId: string) =>
    request<LeadDetailResponse>(`/api/v1/leads/${leadId}`),

  ingestWebsiteLead: (payload: {
    submission_id: string;
    name: string;
    email?: string;
    phone?: string;
    company?: string;
    message?: string;
  }) =>
    request("/api/v1/leads/website", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  ingestInstagramLead: (payload: {
    external_lead_id: string;
    full_name: string;
    username?: string;
    email?: string;
    phone?: string;
    company?: string;
    message?: string;
  }) =>
    request("/api/v1/leads/instagram", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  qualifyLead: (leadId: string) =>
    request(`/api/v1/leads/${leadId}/qualify`, { method: "POST" }),

  scoreLead: (leadId: string) =>
    request(`/api/v1/leads/${leadId}/score`, { method: "POST" }),

  recommendAction: (leadId: string) =>
    request(`/api/v1/leads/${leadId}/recommend-action`, { method: "POST" }),

  listPendingActions: () =>
    request<ActionListResponse>("/api/v1/actions/pending"),

  listAllActions: (status?: ActionStatus | "") => {
    const q = status ? `?status=${status}` : "";
    return request<ActionListResponse>(`/api/v1/actions${q}`);
  },

  approveAction: (actionId: string, reason?: string) =>
    request<LeadActionRecord>(`/api/v1/actions/${actionId}/approve`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || null }),
    }),

  rejectAction: (actionId: string, reason: string) =>
    request<LeadActionRecord>(`/api/v1/actions/${actionId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  executeAction: (actionId: string) =>
    request(`/api/v1/actions/${actionId}/execute`, { method: "POST" }),
};
