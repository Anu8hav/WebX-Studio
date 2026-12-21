-- 0009_auth_and_agent_persistence.sql
-- Additive B05/B06/I03. Migrations 0001-0008 unchanged.
--
-- 1) Session blocklist (B05): JWT logout/session invalidation is enforced in
--    PostgreSQL so a logged-out token cannot be replayed.
-- 2) Candidate snapshots (I03): agent-generated source stored separately from
--    approved revisions; immutable history preserved in project_files and
--    project_snapshots on promotion.
-- 3) Workspace self-bootstrap (B06): an active, authenticated user may create
--    their first workspace and become its owner; owner membership is created
--    atomically with the workspace.
BEGIN;

-- ---------------------------------------------------------------------------
-- 1) Session blocklist
-- ---------------------------------------------------------------------------
CREATE TABLE workspace.session_blocklist (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    jti text NOT NULL,
    user_id uuid NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT session_blocklist_pkey PRIMARY KEY (id),
    CONSTRAINT session_blocklist_jti_key UNIQUE (jti),
    CONSTRAINT session_blocklist_user_fkey FOREIGN KEY (user_id)
      REFERENCES workspace.users(id) ON DELETE CASCADE
);
CREATE INDEX idx_session_blocklist_jti ON workspace.session_blocklist(jti);
CREATE INDEX idx_session_blocklist_expires_at ON workspace.session_blocklist(expires_at);

ALTER TABLE workspace.session_blocklist ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON workspace.session_blocklist FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON workspace.session_blocklist TO site_studio_runtime;

CREATE POLICY session_blocklist_own ON workspace.session_blocklist
  FOR ALL TO site_studio_runtime
  USING (user_id = app.current_user_id())
  WITH CHECK (user_id = app.current_user_id());

-- ---------------------------------------------------------------------------
-- 2) Candidate snapshots (agent source, separate from approved revisions)
-- ---------------------------------------------------------------------------
CREATE TABLE workspace.candidate_snapshots (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    base_revision uuid NOT NULL,
    run_id uuid NOT NULL,
    source_hash text NOT NULL,
    files jsonb NOT NULL DEFAULT '[]'::jsonb,
    verification_summary jsonb DEFAULT '{}'::jsonb,
    quality_summary jsonb DEFAULT '{}'::jsonb,
    compliance_profile jsonb DEFAULT '{}'::jsonb,
    committed boolean NOT NULL DEFAULT false,
    committed_at timestamp with time zone,
    committed_by uuid,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT candidate_snapshots_pkey PRIMARY KEY (id),
    CONSTRAINT valid_candidate_source_hash
      CHECK (source_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT candidate_snapshots_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE CASCADE,
    CONSTRAINT candidate_snapshots_base_fkey FOREIGN KEY (base_revision)
      REFERENCES workspace.project_snapshots(id),
    CONSTRAINT candidate_snapshots_run_fkey FOREIGN KEY (run_id)
      REFERENCES orchestration.agent_runs(id),
    CONSTRAINT candidate_snapshots_created_by_fkey FOREIGN KEY (created_by)
      REFERENCES workspace.users(id)
);
CREATE INDEX idx_candidate_snapshots_project ON workspace.candidate_snapshots(project_id);
CREATE INDEX idx_candidate_snapshots_run ON workspace.candidate_snapshots(run_id);
CREATE INDEX idx_candidate_snapshots_committed ON workspace.candidate_snapshots(committed);

ALTER TABLE workspace.candidate_snapshots ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON workspace.candidate_snapshots FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON workspace.candidate_snapshots TO site_studio_runtime;

CREATE POLICY candidate_snapshots_member_read ON workspace.candidate_snapshots FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY candidate_snapshots_creator_insert ON workspace.candidate_snapshots FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id))
              AND created_by = app.current_user_id());
CREATE POLICY candidate_snapshots_creator_update ON workspace.candidate_snapshots FOR UPDATE
  USING (app.is_member(app.workspace_of_project(project_id))
         AND created_by = app.current_user_id())
  WITH CHECK (app.is_member(app.workspace_of_project(project_id))
         AND created_by = app.current_user_id());

-- ---------------------------------------------------------------------------
-- 3) Workspace self-bootstrap (B06)
-- ---------------------------------------------------------------------------
-- An active, non-admin user may create the workspace they own.
CREATE POLICY workspaces_self_insert ON workspace.workspaces FOR INSERT
  WITH CHECK (app.is_active_user(app.current_user_id())
              AND NOT app.is_platform_admin()
              AND owner_id = app.current_user_id());

-- Open user self-registration: insert through a security-definer function so
-- the trusted backend can create an account without an existing user identity.
-- RLS on users otherwise only permits the account owner to write their own row.
CREATE FUNCTION app.register_user(p_email text, p_full_name text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_id uuid;
BEGIN
  IF NULLIF(btrim(p_email), '') IS NULL THEN
    RAISE EXCEPTION 'email required' USING ERRCODE = '22023';
  END IF;
  INSERT INTO workspace.users (email, full_name, is_active)
    VALUES (btrim(p_email), p_full_name, true)
    RETURNING id INTO v_id;
  RETURN v_id;
END;
$$;
REVOKE ALL ON FUNCTION app.register_user(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.register_user(text, text) TO site_studio_runtime;

-- The bootstrapping user becomes the workspace owner in the same transaction.
-- Done through a security-definer function so the trusted backend can create a
-- first workspace without relying on the insert RLS paths (which are gated on
-- existing membership / platform admin).
CREATE FUNCTION workspace.bootstrap_workspace(p_name text, p_description text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_id uuid;
BEGIN
  IF NOT app.is_active_user(app.current_user_id()) THEN
    RAISE EXCEPTION 'active account required' USING ERRCODE = '42501';
  END IF;
  INSERT INTO workspace.workspaces (name, description, owner_id)
    VALUES (btrim(p_name), p_description, app.current_user_id())
    RETURNING id INTO v_id;
  INSERT INTO workspace.workspace_members (workspace_id, user_id, role)
    VALUES (v_id, app.current_user_id(), 'owner');
  RETURN v_id;
END;
$$;
REVOKE ALL ON FUNCTION workspace.bootstrap_workspace(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION workspace.bootstrap_workspace(text, text) TO site_studio_runtime;

COMMIT;
