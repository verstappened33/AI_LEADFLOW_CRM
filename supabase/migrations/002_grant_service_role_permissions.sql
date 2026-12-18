-- Grant backend service_role privileges on CRM tables
-- (Required on Supabase projects where tables created via SQL Editor do not auto-grant service_role)

GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.leads TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lead_qualifications TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lead_events TO service_role;
