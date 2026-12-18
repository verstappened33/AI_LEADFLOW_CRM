-- Step 5: Action & Routing Automation (Supabase / PostgreSQL)
-- Final hardened migration:
--   1. BEFORE INSERT trigger enforces initial status = PENDING_APPROVAL and NULL lifecycle metadata.
--   2. AFTER INSERT SECURITY DEFINER trigger atomically records initial transition in lead_action_transitions.
--   3. transition_lead_action() SECURITY DEFINER RPC enforces complete state machine (SQLSTATE 23514).
--   4. service_role has NO direct UPDATE on lead_actions and NO direct INSERT on lead_action_transitions.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. lead_actions: Stores deterministic action recommendations, approval state, and execution results
CREATE TABLE IF NOT EXISTS public.lead_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE RESTRICT,
    score_id UUID NOT NULL REFERENCES public.lead_scores(id) ON DELETE RESTRICT,
    action_type TEXT NOT NULL CHECK (
        action_type IN (
            'PRIORITY_FOLLOW_UP',
            'NURTURE_FOLLOW_UP',
            'LOW_PRIORITY_NURTURE',
            'HUMAN_REVIEW'
        )
    ),
    recommended_channel TEXT CHECK (
        recommended_channel IS NULL OR recommended_channel IN ('email', 'crm', 'manual', 'none')
    ),
    priority TEXT NOT NULL CHECK (priority IN ('high', 'medium', 'low')),
    status TEXT NOT NULL CHECK (
        status IN (
            'PENDING_APPROVAL',
            'APPROVED',
            'REJECTED',
            'EXECUTING',
            'EXECUTED',
            'FAILED',
            'EXECUTION_UNKNOWN',
            'CANCELLED'
        )
    ),
    recommendation_reason TEXT NOT NULL,
    action_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    approval_required BOOLEAN NOT NULL DEFAULT TRUE,
    approved_by TEXT,
    approved_at TIMESTAMPTZ,
    rejected_by TEXT,
    rejected_at TIMESTAMPTZ,
    rejection_reason TEXT,
    execution_result JSONB,
    idempotency_key TEXT NOT NULL UNIQUE,
    rule_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_action_approved_metadata CHECK (
        status <> 'APPROVED'
        OR (
            approved_by IS NOT NULL
            AND length(btrim(approved_by)) > 0
            AND approved_at IS NOT NULL
        )
    ),
    CONSTRAINT chk_action_rejected_metadata CHECK (
        status <> 'REJECTED'
        OR (
            rejected_by IS NOT NULL
            AND length(btrim(rejected_by)) > 0
            AND rejected_at IS NOT NULL
            AND rejection_reason IS NOT NULL
            AND length(btrim(rejection_reason)) > 0
        )
    ),
    CONSTRAINT chk_action_executing_requires_approval CHECK (
        status NOT IN ('EXECUTING', 'EXECUTED', 'FAILED', 'EXECUTION_UNKNOWN')
        OR (
            approved_by IS NOT NULL
            AND length(btrim(approved_by)) > 0
            AND approved_at IS NOT NULL
        )
    ),
    CONSTRAINT chk_action_executed_requires_result CHECK (
        status <> 'EXECUTED'
        OR execution_result IS NOT NULL
    ),
    CONSTRAINT chk_action_rejected_never_executed CHECK (
        rejected_at IS NULL
        OR status = 'REJECTED'
    )
);

CREATE INDEX IF NOT EXISTS idx_lead_actions_lead_id_created_at
    ON public.lead_actions (lead_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_lead_actions_score_id
    ON public.lead_actions (score_id);

CREATE INDEX IF NOT EXISTS idx_lead_actions_pending_approval
    ON public.lead_actions (created_at ASC)
    WHERE status = 'PENDING_APPROVAL';

-- 2. lead_action_transitions: Append-only lifecycle audit log per action (written ONLY by DB triggers/RPC)
CREATE TABLE IF NOT EXISTS public.lead_action_transitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action_id UUID NOT NULL REFERENCES public.lead_actions(id) ON DELETE RESTRICT,
    from_status TEXT,
    to_status TEXT NOT NULL CHECK (
        to_status IN (
            'PENDING_APPROVAL',
            'APPROVED',
            'REJECTED',
            'EXECUTING',
            'EXECUTED',
            'FAILED',
            'EXECUTION_UNKNOWN',
            'CANCELLED'
        )
    ),
    actor_id TEXT,
    reason TEXT,
    transition_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lead_action_transitions_action_id_created_at
    ON public.lead_action_transitions (action_id, created_at ASC);

-- 3. BEFORE INSERT trigger: Prevent bypassing the state machine on initial INSERT
CREATE OR REPLACE FUNCTION public.enforce_lead_action_initial_state()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    IF NEW.status <> 'PENDING_APPROVAL' THEN
        RAISE EXCEPTION 'New lead_actions must start in PENDING_APPROVAL (got %).', NEW.status
            USING ERRCODE = '23514';
    END IF;

    IF NEW.approval_required IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION 'All new lead actions must require approval.'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.approved_by IS NOT NULL
       OR NEW.approved_at IS NOT NULL
       OR NEW.rejected_by IS NOT NULL
       OR NEW.rejected_at IS NOT NULL
       OR NEW.rejection_reason IS NOT NULL
       OR NEW.execution_result IS NOT NULL THEN
        RAISE EXCEPTION 'New lead_actions must not pre-populate approval, rejection, or execution metadata.'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_enforce_lead_action_initial_state ON public.lead_actions;
CREATE TRIGGER trg_enforce_lead_action_initial_state
    BEFORE INSERT ON public.lead_actions
    FOR EACH ROW
    EXECUTE FUNCTION public.enforce_lead_action_initial_state();

-- 4. AFTER INSERT trigger: Atomically append the initial PENDING_APPROVAL transition record
CREATE OR REPLACE FUNCTION public.record_initial_lead_action_transition()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.lead_action_transitions (
        action_id,
        from_status,
        to_status,
        actor_id,
        reason,
        transition_metadata,
        created_at
    ) VALUES (
        NEW.id,
        NULL,
        NEW.status,
        NULL,
        NEW.recommendation_reason,
        pg_catalog.jsonb_build_object('rule_version', NEW.rule_version),
        NEW.created_at
    );
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_record_initial_lead_action_transition ON public.lead_actions;
CREATE TRIGGER trg_record_initial_lead_action_transition
    AFTER INSERT ON public.lead_actions
    FOR EACH ROW
    EXECUTE FUNCTION public.record_initial_lead_action_transition();

-- 5. Hardened atomic multi-table transition RPC
CREATE OR REPLACE FUNCTION public.transition_lead_action(
    p_action_id UUID,
    p_expected_from_status TEXT,
    p_to_status TEXT,
    p_actor_id TEXT,
    p_reason TEXT,
    p_event_type TEXT,
    p_transition_metadata JSONB DEFAULT '{}'::jsonb,
    p_execution_result JSONB DEFAULT NULL
)
RETURNS SETOF public.lead_actions
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_updated public.lead_actions%ROWTYPE;
    v_now TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF NOT (
        (
            p_expected_from_status = 'PENDING_APPROVAL'
            AND p_to_status IN ('APPROVED', 'REJECTED', 'CANCELLED')
        )
        OR (
            p_expected_from_status = 'APPROVED'
            AND p_to_status IN ('EXECUTING', 'CANCELLED')
        )
        OR (
            p_expected_from_status = 'EXECUTING'
            AND p_to_status IN ('EXECUTED', 'FAILED', 'EXECUTION_UNKNOWN')
        )
    ) THEN
        RAISE EXCEPTION 'Invalid action transition: % -> %',
            p_expected_from_status, p_to_status
            USING ERRCODE = '23514';
    END IF;

    IF p_to_status = 'APPROVED' AND (p_actor_id IS NULL OR pg_catalog.length(pg_catalog.btrim(p_actor_id)) = 0) THEN
        RAISE EXCEPTION 'Approval requires a non-empty actor_id.'
            USING ERRCODE = '23514';
    END IF;

    IF p_to_status = 'REJECTED' AND (
        p_actor_id IS NULL OR pg_catalog.length(pg_catalog.btrim(p_actor_id)) = 0
        OR p_reason IS NULL OR pg_catalog.length(pg_catalog.btrim(p_reason)) = 0
    ) THEN
        RAISE EXCEPTION 'Rejection requires non-empty actor_id and reason.'
            USING ERRCODE = '23514';
    END IF;

    IF p_to_status = 'EXECUTED' AND p_execution_result IS NULL THEN
        RAISE EXCEPTION 'EXECUTED status requires a non-null execution_result.'
            USING ERRCODE = '23514';
    END IF;

    UPDATE public.lead_actions
    SET
        status = p_to_status,
        updated_at = v_now,
        approved_by = CASE WHEN p_to_status = 'APPROVED' THEN p_actor_id ELSE approved_by END,
        approved_at = CASE WHEN p_to_status = 'APPROVED' THEN v_now ELSE approved_at END,
        rejected_by = CASE WHEN p_to_status = 'REJECTED' THEN p_actor_id ELSE rejected_by END,
        rejected_at = CASE WHEN p_to_status = 'REJECTED' THEN v_now ELSE rejected_at END,
        rejection_reason = CASE WHEN p_to_status = 'REJECTED' THEN p_reason ELSE rejection_reason END,
        execution_result = CASE
            WHEN p_expected_from_status = 'EXECUTING'
                 AND p_to_status IN ('EXECUTED', 'FAILED', 'EXECUTION_UNKNOWN')
                 AND p_execution_result IS NOT NULL
            THEN p_execution_result
            ELSE execution_result
        END
    WHERE id = p_action_id
      AND status = p_expected_from_status
    RETURNING * INTO v_updated;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    INSERT INTO public.lead_action_transitions (
        action_id, from_status, to_status, actor_id, reason, transition_metadata, created_at
    ) VALUES (
        p_action_id,
        p_expected_from_status,
        p_to_status,
        p_actor_id,
        p_reason,
        COALESCE(p_transition_metadata, '{}'::jsonb),
        v_now
    );

    INSERT INTO public.lead_events (
        lead_id, event_type, event_data, created_at
    ) VALUES (
        v_updated.lead_id,
        p_event_type,
        pg_catalog.jsonb_build_object(
            'action_id', v_updated.id,
            'from_status', p_expected_from_status,
            'to_status', p_to_status,
            'actor_id', p_actor_id,
            'reason', p_reason,
            'metadata', COALESCE(p_transition_metadata, '{}'::jsonb)
        ),
        v_now
    );

    RETURN NEXT v_updated;
END;
$$;

-- Security: Enable Row Level Security (RLS) on both tables
ALTER TABLE public.lead_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lead_action_transitions ENABLE ROW LEVEL SECURITY;

-- Restrict privileged functions strictly
REVOKE ALL ON FUNCTION public.enforce_lead_action_initial_state() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.record_initial_lead_action_transition() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.transition_lead_action(
    UUID, TEXT, TEXT, TEXT, TEXT, TEXT, JSONB, JSONB
) FROM PUBLIC, anon, authenticated;

GRANT USAGE ON SCHEMA public TO service_role;
-- lead_actions: INSERT (guarded by BEFORE INSERT trigger) and SELECT only; all updates via RPC
GRANT SELECT, INSERT ON public.lead_actions TO service_role;
-- lead_action_transitions: READ-ONLY for service_role; writes only via SECURITY DEFINER trigger & RPC
REVOKE INSERT, UPDATE, DELETE ON public.lead_action_transitions FROM service_role;
GRANT SELECT ON public.lead_action_transitions TO service_role;
GRANT EXECUTE ON FUNCTION public.transition_lead_action(
    UUID, TEXT, TEXT, TEXT, TEXT, TEXT, JSONB, JSONB
) TO service_role;
