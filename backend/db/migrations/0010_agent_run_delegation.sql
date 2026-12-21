-- 0010_agent_run_delegation.sql
-- Additive P0: user-initiated agent runs + server-authorized delegation grants.
-- Migrations 0001-0009 unchanged.
BEGIN;

ALTER TABLE orchestration.agent_runs
  ADD COLUMN IF NOT EXISTS workspace_id uuid,
  ADD COLUMN IF NOT EXISTS base_revision_id uuid,
  ADD COLUMN IF NOT EXISTS authorized_service text;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'agent_runs_workspace_fkey'
  ) THEN
    ALTER TABLE orchestration.agent_runs
      ADD CONSTRAINT agent_runs_workspace_fkey
      FOREIGN KEY (workspace_id) REFERENCES workspace.workspaces(id) ON DELETE CASCADE;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'agent_runs_base_revision_fkey'
  ) THEN
    ALTER TABLE orchestration.agent_runs
      ADD CONSTRAINT agent_runs_base_revision_fkey
      FOREIGN KEY (base_revision_id, project_id) REFERENCES workspace.project_snapshots(id, project_id) ON DELETE RESTRICT;
  END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_agent_runs_workspace_id ON orchestration.agent_runs(workspace_id);
CREATE INDEX IF NOT EXISTS idx_agent_runs_base_revision_id ON orchestration.agent_runs(base_revision_id);

CREATE TABLE IF NOT EXISTS orchestration.run_delegation_grants (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    run_id uuid NOT NULL,
    project_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    user_id uuid NOT NULL,
    base_revision_id uuid NOT NULL,
    service text NOT NULL,
    scope text NOT NULL,
    grant_kind text NOT NULL,
    secret_hash text NOT NULL,
    jti text,
    parent_grant_id uuid,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT run_delegation_grants_pkey PRIMARY KEY (id),
    CONSTRAINT run_delegation_grants_run_fkey FOREIGN KEY (run_id)
      REFERENCES orchestration.agent_runs(id) ON DELETE CASCADE,
    CONSTRAINT run_delegation_grants_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE CASCADE,
    CONSTRAINT run_delegation_grants_workspace_fkey FOREIGN KEY (workspace_id)
      REFERENCES workspace.workspaces(id) ON DELETE CASCADE,
    CONSTRAINT run_delegation_grants_user_fkey FOREIGN KEY (user_id)
      REFERENCES workspace.users(id) ON DELETE CASCADE,
    CONSTRAINT run_delegation_grants_base_revision_fkey FOREIGN KEY (base_revision_id)
      REFERENCES workspace.project_snapshots(id) ON DELETE RESTRICT,
    CONSTRAINT run_delegation_grants_parent_fkey FOREIGN KEY (parent_grant_id)
      REFERENCES orchestration.run_delegation_grants(id) ON DELETE CASCADE,
    CONSTRAINT valid_run_delegation_scope CHECK (scope IN ('project.files.read', 'project.candidates.write', 'project.files.read project.candidates.write')),
    CONSTRAINT valid_run_delegation_kind CHECK (grant_kind IN ('run_authorization', 'refresh')),
    CONSTRAINT valid_run_delegation_secret_hash CHECK (secret_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT valid_run_delegation_service CHECK (btrim(service) <> '')
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_run_delegation_grants_secret_hash
  ON orchestration.run_delegation_grants(secret_hash);
CREATE INDEX IF NOT EXISTS idx_run_delegation_grants_run_id
  ON orchestration.run_delegation_grants(run_id);
CREATE INDEX IF NOT EXISTS idx_run_delegation_grants_lookup
  ON orchestration.run_delegation_grants(run_id, service, scope, grant_kind);
CREATE INDEX IF NOT EXISTS idx_run_delegation_grants_expires_at
  ON orchestration.run_delegation_grants(expires_at);

ALTER TABLE orchestration.run_delegation_grants ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON orchestration.run_delegation_grants FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON orchestration.run_delegation_grants TO site_studio_runtime;

-- Members can read grants for runs in their workspace (no secret material stored, only hash).
CREATE POLICY run_delegation_grants_member_read ON orchestration.run_delegation_grants FOR SELECT
  USING (app.is_member(workspace_id) AND user_id = app.current_user_id());

-- Inserts/updates happen through trusted runtime transactions after server-side authz checks.
CREATE POLICY run_delegation_grants_member_insert ON orchestration.run_delegation_grants FOR INSERT
  WITH CHECK (app.is_member(workspace_id) AND user_id = app.current_user_id());
CREATE POLICY run_delegation_grants_member_update ON orchestration.run_delegation_grants FOR UPDATE
  USING (app.is_member(workspace_id) AND user_id = app.current_user_id())
  WITH CHECK (app.is_member(workspace_id) AND user_id = app.current_user_id());

-- Capability-only bootstrap lookup. No unauthenticated run-ID lookup or admin
-- GUC is used. The service still independently authenticates at the HTTP edge.
CREATE FUNCTION app.delegation_subject(p_run uuid, p_secret_hash text, p_service text)
RETURNS uuid LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  SELECT r.user_id
  FROM orchestration.agent_runs r
  JOIN orchestration.run_delegation_grants g ON g.run_id = r.id
  JOIN workspace.projects p ON p.id = r.project_id
  JOIN workspace.workspace_members m ON m.workspace_id = p.workspace_id AND m.user_id = r.user_id
  JOIN workspace.users u ON u.id = r.user_id
  WHERE r.id = p_run AND g.secret_hash = p_secret_hash
    AND g.service = p_service AND r.authorized_service = p_service
    AND g.revoked_at IS NULL AND g.used_at IS NULL AND g.expires_at > now()
    AND u.is_active AND u.erased_at IS NULL
  LIMIT 1
$$;
REVOKE ALL ON FUNCTION app.delegation_subject(uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.delegation_subject(uuid, text, text) TO site_studio_runtime;

ALTER TABLE orchestration.agent_runs DROP CONSTRAINT valid_agent_run_status;
DROP POLICY agent_runs_worker_update ON orchestration.agent_runs;
DROP POLICY worker_run_transition ON orchestration.agent_runs;
ALTER TABLE orchestration.agent_runs ALTER COLUMN status TYPE varchar(32);
-- Restore the exact worker transition restrictions from 0005.
CREATE POLICY agent_runs_worker_update ON orchestration.agent_runs FOR UPDATE TO site_studio_worker
  USING (current_setting('app.job_kind', true) = 'run' AND status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'completed', 'failed', 'cancelled'));
CREATE POLICY worker_run_transition ON orchestration.agent_runs AS RESTRICTIVE FOR UPDATE TO site_studio_worker
  USING (current_setting('app.job_kind', true) = 'run' AND status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'completed', 'failed', 'cancelled'));
GRANT INSERT (workspace_id,base_revision_id,authorized_service),
  UPDATE (workspace_id,base_revision_id,authorized_service)
  ON orchestration.agent_runs TO site_studio_runtime;
ALTER TABLE orchestration.agent_runs ADD CONSTRAINT valid_agent_run_status
  CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled', 'awaiting_user_approval'));
ALTER TABLE workspace.candidate_snapshots ADD COLUMN committed_revision_id uuid
  REFERENCES workspace.project_snapshots(id);
ALTER TABLE orchestration.agent_runs ADD COLUMN approval_candidate_id uuid
  REFERENCES workspace.candidate_snapshots(id) ON DELETE SET NULL;
GRANT UPDATE (approval_candidate_id) ON orchestration.agent_runs TO site_studio_runtime;

-- New bindings may only describe the run's actual tenant, actor and base.
CREATE FUNCTION app.check_delegation_binding() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM orchestration.agent_runs r
    JOIN workspace.projects p ON p.id = r.project_id
    WHERE r.id = NEW.run_id AND r.project_id = NEW.project_id
      AND p.workspace_id = NEW.workspace_id AND r.workspace_id = NEW.workspace_id
      AND r.user_id = NEW.user_id AND r.base_revision_id = NEW.base_revision_id
      AND r.authorized_service = NEW.service
  ) THEN
    RAISE EXCEPTION 'delegation binding mismatch' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION app.check_delegation_binding() FROM PUBLIC;
CREATE TRIGGER delegation_binding BEFORE INSERT OR UPDATE ON orchestration.run_delegation_grants
  FOR EACH ROW EXECUTE FUNCTION app.check_delegation_binding();
COMMIT;
