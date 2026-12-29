-- DocuMind migration 009: application roles, grants and row-level security of the private stack.
-- Never apply this to the cloud database: it replaces the owner-only policies from 001.
-- Idempotent. Run it as the owner of the tables with the right to create a BYPASSRLS role.
--
--   documind_ai      FastAPI requests, limited to what app.user_id may see
--   documind_system  FastAPI sign-in, ingestion, reindexing and deletion, bypasses row-level security
--   documind_api     business API, limited to what app.user_id may see, never reads document text
--
-- Roles are created without a password and cannot sign in until the deployment sets one.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'supabase_admin') THEN
        RAISE EXCEPTION '009_private_roles.sql is for the private stack, not for Supabase';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'documind_ai') THEN
        CREATE ROLE documind_ai LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'documind_api') THEN
        CREATE ROLE documind_api LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'documind_system') THEN
        CREATE ROLE documind_system LOGIN BYPASSRLS;
    END IF;
    -- A role that existed before with more rights would silently ignore every policy below.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('documind_ai', 'documind_api', 'documind_system')
               AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls <> (rolname = 'documind_system'))) THEN
        RAISE EXCEPTION 'A DocuMind application role already exists with unexpected attributes';
    END IF;
END
$$;

-- ─── Functions ─────────────────────────────────────────────
-- SECURITY DEFINER, because a policy on organization_memberships that reads the same table recurses.
CREATE OR REPLACE FUNCTION organization_role(p_user uuid, p_organization uuid)
RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT role FROM public.organization_memberships WHERE user_id = p_user AND organization_id = p_organization
$$;

CREATE OR REPLACE FUNCTION organization_is_empty(p_organization uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT NOT EXISTS (SELECT 1 FROM public.organization_memberships WHERE organization_id = p_organization)
$$;

-- Whoever removes a member normally lacks `share` on the documents, so row-level security would keep
-- the member's grants and they would revive if the person were added again. The limits are those of
-- removing a member: owners act on everybody, admins on everybody except owners.
CREATE OR REPLACE FUNCTION revoke_member_grants(p_organization uuid, p_user uuid)
RETURNS integer LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    WITH gone AS (
        DELETE FROM public.document_permissions p USING public.documents d
        WHERE d.id = p.document_id AND d.organization_id = p_organization AND p.grantee_user_id = p_user
          AND (public.organization_role((SELECT auth.uid()), p_organization) = 'owner'
               OR (public.organization_role((SELECT auth.uid()), p_organization) = 'admin'
                   AND public.organization_role(p_user, p_organization) IS DISTINCT FROM 'owner'))
        RETURNING 1)
    SELECT count(*)::integer FROM gone
$$;

-- Lets the gateway file a refused access under the organization of a document its user cannot see.
-- The result is for the audit event only and must not be returned to that user.
CREATE OR REPLACE FUNCTION document_organization(p_document uuid)
RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT organization_id FROM public.documents WHERE id = p_document
$$;

REVOKE ALL ON FUNCTION has_document_permission(uuid, uuid, text), organization_role(uuid, uuid),
    organization_is_empty(uuid), revoke_member_grants(uuid, uuid), document_organization(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION has_document_permission(uuid, uuid, text) TO documind_ai, documind_system, documind_api;
GRANT EXECUTE ON FUNCTION organization_role(uuid, uuid) TO documind_ai, documind_api;
GRANT EXECUTE ON FUNCTION organization_is_empty(uuid), revoke_member_grants(uuid, uuid), document_organization(uuid)
    TO documind_api;

-- ─── Grants ────────────────────────────────────────────────
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM documind_ai, documind_system, documind_api;
GRANT USAGE ON SCHEMA auth TO documind_ai, documind_system, documind_api;

-- FastAPI requests. Deletion and results of ingestion belong to documind_system.
GRANT SELECT (id, email, full_name, role, is_active, is_verified, documents_processed, queries_made, ai_tokens_used,
              daily_queries_count, daily_queries_date, created_at, updated_at) ON users TO documind_ai;
GRANT UPDATE (queries_made, ai_tokens_used, daily_queries_count, daily_queries_date, updated_at) ON users TO documind_ai;
GRANT SELECT, INSERT, UPDATE (status, error_message, updated_at) ON documents TO documind_ai;
GRANT SELECT, INSERT ON ingestion_jobs, query_history TO documind_ai;
GRANT SELECT ON document_chunks, chunk_embeddings, embedding_indexes, organization_memberships, groups,
    group_memberships, document_permissions TO documind_ai;
GRANT INSERT ON audit_events TO documind_ai;

GRANT SELECT, INSERT, UPDATE (documents_processed, updated_at) ON users TO documind_system;
GRANT SELECT, UPDATE, DELETE ON documents TO documind_system;
GRANT SELECT, INSERT, UPDATE, DELETE ON refresh_sessions, ingestion_jobs, document_chunks, embedding_indexes,
    chunk_embeddings TO documind_system;
GRANT SELECT, DELETE ON query_history, document_permissions TO documind_system;
GRANT SELECT ON organizations, organization_memberships, groups, group_memberships TO documind_system;
GRANT SELECT, INSERT ON audit_events TO documind_system;

-- The business API never reads file names, extracted text, analyses, chunks, answers or credentials.
GRANT SELECT (id, email, full_name, is_active) ON users TO documind_api;
GRANT SELECT (id, user_id, organization_id) ON documents TO documind_api;
GRANT SELECT, INSERT ON organizations TO documind_api;
GRANT SELECT, INSERT, UPDATE (role), DELETE ON organization_memberships TO documind_api;
GRANT SELECT, INSERT, DELETE ON groups, group_memberships, document_permissions TO documind_api;
GRANT SELECT, INSERT ON audit_events TO documind_api;

-- ─── Policies ──────────────────────────────────────────────
-- 001 lets the owner see a document unconditionally. That would survive removal from the
-- organization, and permissive policies are combined with OR, so they have to go.
DROP POLICY IF EXISTS docs_select_own ON documents;
DROP POLICY IF EXISTS docs_insert_own ON documents;
DROP POLICY IF EXISTS docs_update_own ON documents;
DROP POLICY IF EXISTS docs_delete_own ON documents;
DROP POLICY IF EXISTS chunks_select_own ON document_chunks;

DROP POLICY IF EXISTS private_users_directory ON users;
CREATE POLICY private_users_directory ON users FOR SELECT TO documind_api USING (true);

DROP POLICY IF EXISTS private_documents_select ON documents;
CREATE POLICY private_documents_select ON documents FOR SELECT TO documind_ai, documind_api
    USING (has_document_permission((SELECT auth.uid()), id, 'read'));
DROP POLICY IF EXISTS private_documents_insert ON documents;
CREATE POLICY private_documents_insert ON documents FOR INSERT TO documind_ai
    WITH CHECK (user_id = (SELECT auth.uid()) AND (organization_id IS NULL
                OR organization_role((SELECT auth.uid()), organization_id) IN ('owner', 'admin', 'member')));
DROP POLICY IF EXISTS private_documents_update ON documents;
CREATE POLICY private_documents_update ON documents FOR UPDATE TO documind_ai
    USING (has_document_permission((SELECT auth.uid()), id, 'manage'));

-- A subquery on documents, so that the function runs once per document and not once per chunk.
DROP POLICY IF EXISTS private_chunks_select ON document_chunks;
CREATE POLICY private_chunks_select ON document_chunks FOR SELECT TO documind_ai
    USING (document_id IN (SELECT d.id FROM documents d
                           WHERE has_document_permission((SELECT auth.uid()), d.id, 'query')));
DROP POLICY IF EXISTS private_embeddings_select ON chunk_embeddings;
CREATE POLICY private_embeddings_select ON chunk_embeddings FOR SELECT TO documind_ai
    USING (chunk_id IN (SELECT c.id FROM document_chunks c));
DROP POLICY IF EXISTS private_indexes_select ON embedding_indexes;
CREATE POLICY private_indexes_select ON embedding_indexes FOR SELECT TO documind_ai USING (true);

-- Visible with the document: a hidden job would make a running upload look abandoned.
DROP POLICY IF EXISTS private_jobs_select ON ingestion_jobs;
CREATE POLICY private_jobs_select ON ingestion_jobs FOR SELECT TO documind_ai
    USING (has_document_permission((SELECT auth.uid()), document_id, 'read'));
DROP POLICY IF EXISTS private_jobs_insert ON ingestion_jobs;
CREATE POLICY private_jobs_insert ON ingestion_jobs FOR INSERT TO documind_ai
    WITH CHECK (has_document_permission((SELECT auth.uid()), document_id, 'manage'));

DROP POLICY IF EXISTS private_organizations_select ON organizations;
CREATE POLICY private_organizations_select ON organizations FOR SELECT TO documind_api
    USING (organization_role((SELECT auth.uid()), id) IS NOT NULL);
DROP POLICY IF EXISTS private_organizations_insert ON organizations;
CREATE POLICY private_organizations_insert ON organizations FOR INSERT TO documind_api
    WITH CHECK ((SELECT auth.uid()) IS NOT NULL);

DROP POLICY IF EXISTS private_memberships_own ON organization_memberships;
CREATE POLICY private_memberships_own ON organization_memberships FOR SELECT TO documind_ai
    USING (user_id = (SELECT auth.uid()));
DROP POLICY IF EXISTS private_memberships_select ON organization_memberships;
CREATE POLICY private_memberships_select ON organization_memberships FOR SELECT TO documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) IS NOT NULL);
-- The first member of a new organization is its creator. Afterwards owners manage everybody and
-- admins manage everybody except owners.
DROP POLICY IF EXISTS private_memberships_insert ON organization_memberships;
CREATE POLICY private_memberships_insert ON organization_memberships FOR INSERT TO documind_api
    WITH CHECK (organization_role((SELECT auth.uid()), organization_id) = 'owner'
                OR (organization_role((SELECT auth.uid()), organization_id) = 'admin' AND role <> 'owner')
                OR (role = 'owner' AND user_id = (SELECT auth.uid()) AND organization_is_empty(organization_id)));
DROP POLICY IF EXISTS private_memberships_update ON organization_memberships;
CREATE POLICY private_memberships_update ON organization_memberships FOR UPDATE TO documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) = 'owner'
           OR (organization_role((SELECT auth.uid()), organization_id) = 'admin' AND role <> 'owner'));
DROP POLICY IF EXISTS private_memberships_delete ON organization_memberships;
CREATE POLICY private_memberships_delete ON organization_memberships FOR DELETE TO documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) = 'owner'
           OR (organization_role((SELECT auth.uid()), organization_id) = 'admin' AND role <> 'owner'));

DROP POLICY IF EXISTS private_groups_select ON groups;
CREATE POLICY private_groups_select ON groups FOR SELECT TO documind_ai, documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) IS NOT NULL);
DROP POLICY IF EXISTS private_groups_insert ON groups;
CREATE POLICY private_groups_insert ON groups FOR INSERT TO documind_api
    WITH CHECK (organization_role((SELECT auth.uid()), organization_id) IN ('owner', 'admin'));
DROP POLICY IF EXISTS private_groups_delete ON groups;
CREATE POLICY private_groups_delete ON groups FOR DELETE TO documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) IN ('owner', 'admin'));

DROP POLICY IF EXISTS private_group_members_own ON group_memberships;
CREATE POLICY private_group_members_own ON group_memberships FOR SELECT TO documind_ai
    USING (user_id = (SELECT auth.uid()));
DROP POLICY IF EXISTS private_group_members_select ON group_memberships;
CREATE POLICY private_group_members_select ON group_memberships FOR SELECT TO documind_api
    USING (group_id IN (SELECT g.id FROM groups g));
DROP POLICY IF EXISTS private_group_members_insert ON group_memberships;
CREATE POLICY private_group_members_insert ON group_memberships FOR INSERT TO documind_api
    WITH CHECK (EXISTS (SELECT 1 FROM groups g WHERE g.id = group_id
                        AND organization_role((SELECT auth.uid()), g.organization_id) IN ('owner', 'admin')
                        AND organization_role(user_id, g.organization_id) IS NOT NULL));
DROP POLICY IF EXISTS private_group_members_delete ON group_memberships;
CREATE POLICY private_group_members_delete ON group_memberships FOR DELETE TO documind_api
    USING (EXISTS (SELECT 1 FROM groups g WHERE g.id = group_id
                   AND organization_role((SELECT auth.uid()), g.organization_id) IN ('owner', 'admin')));

-- A request needs only the grants that reach the user; whoever may share sees all of them.
DROP POLICY IF EXISTS private_permissions_own ON document_permissions;
CREATE POLICY private_permissions_own ON document_permissions FOR SELECT TO documind_ai
    USING (grantee_user_id = (SELECT auth.uid()) OR grantee_group_id IN (SELECT gm.group_id FROM group_memberships gm));
DROP POLICY IF EXISTS private_permissions_select ON document_permissions;
CREATE POLICY private_permissions_select ON document_permissions FOR SELECT TO documind_api
    USING (has_document_permission((SELECT auth.uid()), document_id, 'share'));
-- Nobody passes on a permission they do not hold, and nothing is granted outside the organization.
DROP POLICY IF EXISTS private_permissions_insert ON document_permissions;
CREATE POLICY private_permissions_insert ON document_permissions FOR INSERT TO documind_api
    WITH CHECK (granted_by = (SELECT auth.uid())
                AND has_document_permission((SELECT auth.uid()), document_id, 'share')
                AND has_document_permission((SELECT auth.uid()), document_id, permission)
                AND EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND (
                    organization_role(grantee_user_id, d.organization_id) IS NOT NULL
                    OR EXISTS (SELECT 1 FROM groups g
                               WHERE g.id = grantee_group_id AND g.organization_id = d.organization_id))));
DROP POLICY IF EXISTS private_permissions_delete ON document_permissions;
CREATE POLICY private_permissions_delete ON document_permissions FOR DELETE TO documind_api
    USING (has_document_permission((SELECT auth.uid()), document_id, 'share'));

-- Events can be added in one's own name only. No role above has UPDATE, DELETE or TRUNCATE.
DROP POLICY IF EXISTS private_audit_insert ON audit_events;
CREATE POLICY private_audit_insert ON audit_events FOR INSERT TO documind_ai, documind_api
    WITH CHECK (actor_user_id IS NOT DISTINCT FROM (SELECT auth.uid()));
DROP POLICY IF EXISTS private_audit_select ON audit_events;
CREATE POLICY private_audit_select ON audit_events FOR SELECT TO documind_api
    USING (organization_role((SELECT auth.uid()), organization_id) IN ('owner', 'admin', 'auditor'));
