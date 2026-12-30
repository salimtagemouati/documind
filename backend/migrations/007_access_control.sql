-- DocuMind migration 007: organizations, groups, document permissions and audit events.
-- Additive and idempotent. Existing documents keep organization_id NULL and stay owner-only.
CREATE TABLE IF NOT EXISTS organizations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        varchar(200) NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS organization_memberships (
    organization_id uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            varchar(20) NOT NULL CONSTRAINT ck_membership_role CHECK (role IN ('owner','admin','member','auditor')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (organization_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_organization_memberships_user_id ON organization_memberships(user_id);

CREATE TABLE IF NOT EXISTS groups (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name            varchar(200) NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (organization_id, name)
);

CREATE TABLE IF NOT EXISTS group_memberships (
    group_id   uuid NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (group_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_group_memberships_user_id ON group_memberships(user_id);

ALTER TABLE documents ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES organizations(id) ON DELETE RESTRICT;
CREATE INDEX IF NOT EXISTS ix_documents_organization_id ON documents(organization_id);

CREATE TABLE IF NOT EXISTS document_permissions (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id      uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    grantee_user_id  uuid REFERENCES users(id) ON DELETE CASCADE,
    grantee_group_id uuid REFERENCES groups(id) ON DELETE CASCADE,
    permission       varchar(20) NOT NULL CONSTRAINT ck_document_permission CHECK (permission IN ('read','query','manage','delete','share')),
    granted_by       uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_one_grantee CHECK ((grantee_user_id IS NULL) <> (grantee_group_id IS NULL)),
    CONSTRAINT uq_document_user_permission UNIQUE (document_id, grantee_user_id, permission),
    CONSTRAINT uq_document_group_permission UNIQUE (document_id, grantee_group_id, permission)
);
CREATE INDEX IF NOT EXISTS ix_document_permissions_grantee_user_id ON document_permissions(grantee_user_id);
CREATE INDEX IF NOT EXISTS ix_document_permissions_grantee_group_id ON document_permissions(grantee_group_id);

-- No foreign keys: an event must outlive the user, document or organization it describes.
CREATE TABLE IF NOT EXISTS audit_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    occurred_at     timestamptz NOT NULL DEFAULT now(),
    organization_id uuid,
    actor_user_id   uuid,
    action          varchar(64) NOT NULL,
    resource_type   varchar(32),
    resource_id     varchar(64),
    outcome         varchar(16) NOT NULL CONSTRAINT ck_audit_outcome CHECK (outcome IN ('success','denied','failure')),
    correlation_id  varchar(64),
    provider        varchar(64),
    model           varchar(200),
    latency_ms      integer,
    error_category  varchar(64),
    detail          jsonb
);
CREATE INDEX IF NOT EXISTS ix_audit_events_org_time ON audit_events(organization_id, occurred_at DESC, id DESC);

-- The single definition of document access, used by RLS, FastAPI and the business API.
--   personal document (organization_id NULL): the owner, and nobody else;
--   organization document: only current members of that organization, and then only the
--   owner of the document or a holder of a direct or group grant.
-- Organization owners and admins get no implicit access to document content.
-- manage implies query and read; query, delete and share each imply read.
CREATE OR REPLACE FUNCTION has_document_permission(p_user uuid, p_document uuid, p_permission text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.documents d
        WHERE d.id = p_document AND p_user IS NOT NULL
          AND p_permission IN ('read','query','manage','delete','share')
          AND CASE WHEN d.organization_id IS NULL THEN d.user_id = p_user
              ELSE EXISTS (SELECT 1 FROM public.organization_memberships m
                           WHERE m.organization_id = d.organization_id AND m.user_id = p_user)
               AND (d.user_id = p_user OR EXISTS (
                    SELECT 1 FROM public.document_permissions p
                    LEFT JOIN public.groups g ON g.id = p.grantee_group_id AND g.organization_id = d.organization_id
                    LEFT JOIN public.group_memberships gm ON gm.group_id = g.id AND gm.user_id = p_user
                    WHERE p.document_id = d.id
                      AND (p.grantee_user_id = p_user OR gm.user_id IS NOT NULL)
                      AND (p.permission = p_permission
                           OR p_permission = 'read'
                           OR (p_permission = 'query' AND p.permission = 'manage'))))
              END)
$$;

ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE group_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON organizations, organization_memberships, groups, group_memberships, document_permissions, audit_events FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON organizations, organization_memberships, groups, group_memberships, document_permissions, audit_events FROM authenticated;
    END IF;
END
$$;
