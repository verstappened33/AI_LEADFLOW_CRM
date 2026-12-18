export type LeadSource = "instagram" | "website";
export type LeadClassification = "HOT" | "WARM" | "COLD";
export type ActionStatus =
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "EXECUTING"
  | "EXECUTED"
  | "FAILED"
  | "EXECUTION_UNKNOWN"
  | "CANCELLED";

export interface LeadSummaryItem {
  lead_id: string;
  name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  source: LeadSource;
  classification: LeadClassification | null;
  score: number | null;
  qualification_confidence: number | null;
  review_required: boolean;
  latest_action_status: string | null;
  created_at: string;
}

export interface PaginatedLeadsResponse {
  items: LeadSummaryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface EvidenceItem {
  field: string;
  quote: string;
  evidence_type: "explicit" | "inferred";
  confidence?: number | null;
}

export interface StoredQualificationRecord {
  id: string;
  lead_id: string;
  intent: string;
  budget: number | null;
  budget_status?: string | null;
  currency: string | null;
  timeline: {
    raw_text: string;
    timeframe_category: string;
    target_date?: string | null;
  } | null;
  urgency: string;
  company_size: number | null;
  industry: string | null;
  requirements: string[];
  decision_maker_likelihood: string;
  pain_points: string[];
  missing_information: string[];
  confidence: number;
  evidence: EvidenceItem[];
  contradictions_detected?: boolean;
  contradiction_reasons?: string[];
  conflicting_evidence?: EvidenceItem[];
  reasoning: string;
  prompt_version: string;
  qualification_status: "success" | "failed";
  created_at: string;
}

export interface StoredScoreRecord {
  id: string;
  lead_id: string;
  score: number;
  classification: LeadClassification;
  buying_readiness_score: number;
  business_fit_score: number;
  factor_scores: Record<string, number>;
  maximum_factor_scores: Record<string, number>;
  factor_explanations: Record<string, string>;
  qualification_confidence: number;
  review_required: boolean;
  review_reasons: string[];
  icp_profile_id: string | null;
  icp_snapshot?: Record<string, unknown> | null;
  scoring_version: string;
  created_at: string;
}

export interface ActionTransitionRecord {
  id: string;
  action_id: string;
  from_status: ActionStatus | null;
  to_status: ActionStatus;
  actor_id: string | null;
  reason: string | null;
  transition_metadata: Record<string, unknown>;
  created_at: string;
}

export interface LeadActionRecord {
  id: string;
  lead_id: string;
  score_id: string;
  action_type: string;
  recommended_channel: string;
  priority: "high" | "medium" | "low";
  status: ActionStatus;
  recommendation_reason: string;
  action_payload: Record<string, unknown>;
  approval_required: boolean;
  approved_by: string | null;
  approved_at: string | null;
  rejected_by: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
  execution_result: Record<string, unknown> | null;
  idempotency_key: string;
  rule_version: string;
  created_at: string;
  updated_at: string;
}

export interface LeadEventRecord {
  id: string;
  lead_id: string;
  event_type: string;
  event_data: Record<string, unknown>;
  created_at: string;
}

export interface LeadDetailResponse {
  lead: {
    lead_id: string;
    source: LeadSource;
    name: string;
    email: string | null;
    phone: string | null;
    company: string | null;
    message: string | null;
    source_metadata: Record<string, unknown>;
    created_at: string;
  };
  qualifications: StoredQualificationRecord[];
  scores: StoredScoreRecord[];
  actions: { action: LeadActionRecord; transitions: ActionTransitionRecord[] }[];
  events: LeadEventRecord[];
}

export interface DashboardSummaryResponse {
  kpis: {
    total_leads: number;
    hot_leads: number;
    warm_leads: number;
    cold_leads: number;
    unscored_leads: number;
    pending_approvals: number;
    review_required_leads: number;
  };
  classification_distribution: Record<string, number>;
  source_distribution: Record<string, number>;
  intake_trend: { date: string; count: number }[];
  funnel: { stage: string; count: number }[];
}

export interface DashboardActivityResponse {
  items: {
    id: string;
    lead_id: string;
    lead_name: string | null;
    event_type: string;
    event_data: Record<string, unknown>;
    created_at: string;
  }[];
  total: number;
}

export interface ActionListResponse {
  actions: LeadActionRecord[];
  total: number;
}
