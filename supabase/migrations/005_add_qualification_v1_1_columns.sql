-- Step 7 QA Hardening: Persist v1.1.0 qualification fields in lead_qualifications
-- Safe, additive, backward-compatible migration.

ALTER TABLE public.lead_qualifications
    ADD COLUMN IF NOT EXISTS budget_status TEXT CHECK (
        budget_status IS NULL OR budget_status IN ('APPROVED', 'NOT_APPROVED', 'UNKNOWN', 'CONTRADICTORY')
    ),
    ADD COLUMN IF NOT EXISTS contradictions_detected BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS contradiction_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS conflicting_evidence JSONB NOT NULL DEFAULT '[]'::jsonb;
