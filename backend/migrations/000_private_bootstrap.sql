-- DocuMind migration 000: what Supabase provides and a plain PostgreSQL server does not.
-- Private stack only. Idempotent, and changes nothing that already exists.
-- Migrations 004 and 005 revoke from anon and authenticated, and 001 defines policies on auth.uid().
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        CREATE ROLE anon NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE ROLE authenticated NOLOGIN;
    END IF;
    IF to_regnamespace('auth') IS NULL THEN
        CREATE SCHEMA auth;
    END IF;
    IF to_regprocedure('auth.uid()') IS NULL THEN
        -- Set per transaction by the services. After such a transaction the setting reads as '',
        -- not as missing, and both mean that nobody is signed in.
        CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE SET search_path = pg_catalog AS
            'SELECT NULLIF(current_setting(''app.user_id'', true), '''')::uuid';
    END IF;
END
$$;
