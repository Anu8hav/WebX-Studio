-- 0006_backend_integration.sql
-- Additive B03 backend integration. Migrations 0001-0005 and schema.sql unchanged.
BEGIN;

CREATE TABLE orchestration.project_messages (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    user_id uuid NOT NULL,
    role character varying(20) NOT NULL,
    content text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_project_message_role CHECK (((role)::text = ANY (ARRAY['user'::text, 'assistant'::text, 'system'::text]))),
    CONSTRAINT valid_project_message_content CHECK ((btrim(content) <> ''::text)),
    CONSTRAINT project_messages_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE CASCADE,
    CONSTRAINT project_messages_user_fkey FOREIGN KEY (user_id)
      REFERENCES workspace.users(id)
);

CREATE TABLE orchestration.project_plans (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    revision integer NOT NULL,
    plan jsonb NOT NULL,
    approved_by uuid NOT NULL,
    approved_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_project_plan_revision CHECK ((revision > 0)),
    CONSTRAINT valid_project_plan_document CHECK ((jsonb_typeof(plan) = 'object'::text)),
    CONSTRAINT project_plans_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE CASCADE,
    CONSTRAINT project_plans_approved_by_fkey FOREIGN KEY (approved_by)
      REFERENCES workspace.users(id),
    CONSTRAINT project_plans_project_revision_key UNIQUE (project_id, revision)
);

CREATE TABLE workspace.project_snapshots (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    label text NOT NULL,
    source_revision integer NOT NULL,
    manifest jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_snapshot_revision CHECK ((source_revision > 0)),
    CONSTRAINT valid_snapshot_manifest CHECK ((jsonb_typeof(manifest) = 'array'::text)),
    CONSTRAINT project_snapshots_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE CASCADE,
    CONSTRAINT project_snapshots_created_by_fkey FOREIGN KEY (created_by)
      REFERENCES workspace.users(id),
    CONSTRAINT project_snapshots_id_project_key UNIQUE (id, project_id)
);

-- Build provenance points only at a snapshot of the same project. Only the
-- new column is cleared if a snapshot is deleted; project_id is never nulled.
ALTER TABLE build.builds ADD COLUMN source_snapshot_id uuid;
ALTER TABLE build.builds ADD CONSTRAINT builds_source_snapshot_fkey
  FOREIGN KEY (source_snapshot_id, project_id)
  REFERENCES workspace.project_snapshots (id, project_id)
  ON DELETE SET NULL (source_snapshot_id);

ALTER TABLE orchestration.project_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration.project_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.project_snapshots ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON orchestration.project_messages, orchestration.project_plans,
  workspace.project_snapshots FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON orchestration.project_messages,
  orchestration.project_plans, workspace.project_snapshots TO site_studio_runtime;
GRANT SELECT ON orchestration.project_messages, orchestration.project_plans,
  workspace.project_snapshots TO site_studio_readonly;

-- 0005 granted build columns explicitly; the new provenance column needs its
-- own backend grant. Worker roles keep their existing table-level SELECT.
GRANT INSERT (source_snapshot_id), UPDATE (source_snapshot_id)
  ON build.builds TO site_studio_runtime;

-- The approved schema granted runtime build write columns but had no member
-- RLS write policy. Add the missing policies; worker restrictive policies still
-- apply only to the assigned worker login.
CREATE POLICY builds_member_insert ON build.builds FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY builds_member_update ON build.builds FOR UPDATE
  USING (app.is_member(app.workspace_of_project(project_id)))
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));

-- Private project content: active workspace members only. Actor columns are
-- fixed to the authenticated backend identity. No UPDATE/DELETE policy exists,
-- so conversation, approvals and snapshots are append-only under RLS.
CREATE POLICY project_messages_member_read ON orchestration.project_messages FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_messages_member_insert ON orchestration.project_messages FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id))
              AND user_id = app.current_user_id());

CREATE POLICY project_plans_member_read ON orchestration.project_plans FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_plans_member_insert ON orchestration.project_plans FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id))
              AND approved_by = app.current_user_id());

CREATE POLICY project_snapshots_member_read ON workspace.project_snapshots FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_snapshots_member_insert ON workspace.project_snapshots FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id))
              AND created_by = app.current_user_id());

COMMIT;
