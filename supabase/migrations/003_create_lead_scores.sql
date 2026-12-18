-- Step 4: Persistent Lead Scoring & Configurable ICP Profiles (Supabase / PostgreSQL)
-- Tables: icp_profiles, lead_scores

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. icp_profiles: Configurable Ideal Customer Profiles (0, 1, or many)
CREATE TABLE IF NOT EXISTS public.icp_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_name TEXT NOT NULL,
    target_industries JSONB NOT NULL DEFAULT '[]'::jsonb,
    company_size_ranges JSONB NOT NULL DEFAULT '[]'::jsonb,
    minimum_budget NUMERIC,
    preferred_budget NUMERIC,
    target_geographies JSONB NOT NULL DEFAULT '[]'::jsonb,
    target_requirements JSONB NOT NULL DEFAULT '[]'::jsonb,
    scoring_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. lead_scores: Preserves full scoring history per lead (never overwrites prior scores)
CREATE TABLE IF NOT EXISTS public.lead_scores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100),
    classification TEXT NOT NULL CHECK (classification IN ('HOT', 'WARM', 'COLD')),
    buying_readiness_score INTEGER NOT NULL CHECK (buying_readiness_score >= 0 AND buying_readiness_score <= 80),
    business_fit_score INTEGER NOT NULL CHECK (business_fit_score >= 0 AND business_fit_score <= 20),
    factor_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
    factor_explanations JSONB NOT NULL DEFAULT '{}'::jsonb,
    qualification_confidence DOUBLE PRECISION NOT NULL CHECK (qualification_confidence >= 0.0 AND qualification_confidence <= 1.0),
    review_required BOOLEAN NOT NULL DEFAULT FALSE,
    review_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    icp_profile_id UUID REFERENCES public.icp_profiles(id) ON DELETE SET NULL,
    icp_snapshot JSONB,
    scoring_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_score_components_sum
        CHECK (score = buying_readiness_score + business_fit_score)
);

CREATE INDEX IF NOT EXISTS idx_lead_scores_lead_id_created_at
    ON public.lead_scores (lead_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_lead_scores_classification
    ON public.lead_scores (classification);

CREATE INDEX IF NOT EXISTS idx_lead_scores_review_required
    ON public.lead_scores (review_required)
    WHERE review_required = TRUE;

-- Security: Enable Row Level Security (RLS) with backend-only service_role grants
ALTER TABLE public.icp_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lead_scores ENABLE ROW LEVEL SECURITY;

GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.icp_profiles TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lead_scores TO service_role;
