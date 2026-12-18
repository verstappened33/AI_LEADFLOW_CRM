-- Step 3: Persistent CRM Database Schema (Supabase / PostgreSQL)
-- Tables: leads, lead_qualifications, lead_events

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. leads: Stores canonical normalized lead records
CREATE TABLE IF NOT EXISTS public.leads (
    id UUID PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('instagram', 'website')),
    external_id TEXT,
    name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    company TEXT,
    message TEXT,
    source_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Atomic duplicate protection on (source, external_id) for non-null external IDs.
-- Intentionally NO unique constraint on email or phone so legitimate leads sharing
-- contact details are preserved as possible-match review candidates.
CREATE UNIQUE INDEX IF NOT EXISTS uq_leads_source_external_id
    ON public.leads (source, external_id)
    WHERE external_id IS NOT NULL;

-- Non-unique lookup indexes for possible-match queries
CREATE INDEX IF NOT EXISTS idx_leads_email
    ON public.leads (email)
    WHERE email IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_leads_phone
    ON public.leads (phone)
    WHERE phone IS NOT NULL;

-- 2. lead_qualifications: Stores AI qualification outputs & requalification history
CREATE TABLE IF NOT EXISTS public.lead_qualifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE CASCADE,
    intent TEXT NOT NULL CHECK (intent IN ('high', 'medium', 'low', 'unknown')),
    budget NUMERIC,
    currency TEXT,
    timeline JSONB,
    urgency TEXT NOT NULL CHECK (urgency IN ('high', 'medium', 'low', 'unknown')),
    company_size INTEGER CHECK (company_size IS NULL OR company_size >= 1),
    industry TEXT,
    requirements JSONB NOT NULL DEFAULT '[]'::jsonb,
    decision_maker_likelihood TEXT NOT NULL CHECK (decision_maker_likelihood IN ('high', 'medium', 'low', 'unknown')),
    pain_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_information JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    reasoning TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    qualification_status TEXT NOT NULL CHECK (qualification_status IN ('success', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lead_qualifications_lead_id_created_at
    ON public.lead_qualifications (lead_id, created_at DESC);

-- 3. lead_events: Audit trail of intake, duplicate detection, qualification, and future actions
CREATE TABLE IF NOT EXISTS public.lead_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    event_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lead_events_lead_id_created_at
    ON public.lead_events (lead_id, created_at DESC);

-- Security: Enable Row Level Security (RLS) on all tables.
-- With no anon/authenticated policies granted, only the backend service_role
-- key (which bypasses RLS) can read or write CRM records.
ALTER TABLE public.leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lead_qualifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lead_events ENABLE ROW LEVEL SECURITY;
