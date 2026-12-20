-- 0002_integrity.sql
-- Phase 2: integrity hardening. Transactional. No silent data deletes.
-- Apply after 0001_baseline.sql on PostgreSQL 16.
-- Existing-data validation: fails on inconsistent rows (fix/backfill manually, then rerun).

BEGIN;

-- ---------------------------------------------------------------------------
-- Preflight validation (no mutations). Fail loud on existing bad data.
-- ---------------------------------------------------------------------------
DO $$
DECLARE v_count bigint;
BEGIN
  SELECT count(*) INTO v_count
  FROM workspace.workspaces w
  LEFT JOIN workspace.workspace_members m
    ON m.workspace_id = w.id AND m.user_id = w.owner_id AND m.role = 'owner'
  WHERE m.id IS NULL;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % workspace(s) missing owner membership row (workspace_id/user_id role=owner)', v_count;
  END IF;

  SELECT count(*) INTO v_count FROM (
    SELECT workspace_id FROM workspace.workspace_members WHERE role='owner'
    GROUP BY workspace_id HAVING count(*) > 1
  ) d;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % workspace(s) have multiple owner members', v_count;
  END IF;

  SELECT count(*) INTO v_count
  FROM workspace.projects p
  LEFT JOIN workspace.workspace_members m
    ON m.workspace_id = p.workspace_id AND m.user_id = p.created_by
  WHERE m.id IS NULL;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % project(s) have creator not in workspace', v_count;
  END IF;

  SELECT count(*) INTO v_count
  FROM orchestration.agent_runs r
  JOIN workspace.projects p ON p.id = r.project_id
  LEFT JOIN workspace.workspace_members m
    ON m.workspace_id = p.workspace_id AND m.user_id = r.user_id
  WHERE m.id IS NULL;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % agent_run(s) have user not in project workspace', v_count;
  END IF;

  SELECT count(*) INTO v_count
  FROM build.builds b
  JOIN orchestration.agent_runs r ON r.id = b.run_id
  WHERE b.run_id IS NOT NULL AND r.project_id <> b.project_id;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % build(s) reference agent_run from different project', v_count;
  END IF;

  SELECT count(*) INTO v_count
  FROM privacy.deletion_jobs j
  LEFT JOIN privacy.privacy_requests pr ON pr.id = j.request_id AND pr.user_id = j.user_id
  WHERE pr.id IS NULL;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % deletion_job(s) have request/user mismatch', v_count;
  END IF;

  SELECT count(*) INTO v_count FROM orchestration.agent_runs
  WHERE started_at IS NOT NULL AND completed_at IS NOT NULL AND completed_at < started_at;
  IF v_count > 0 THEN
    RAISE EXCEPTION 'integrity preflight failed: % agent_run(s) have completed_at < started_at', v_count;
  END IF;

  IF EXISTS (SELECT 1 FROM workspace.users WHERE is_active IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.users.is_active contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.users WHERE created_at IS NULL OR updated_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.users created_at/updated_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.workspaces WHERE created_at IS NULL OR updated_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.workspaces created_at/updated_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.projects WHERE created_at IS NULL OR updated_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.projects created_at/updated_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.project_files WHERE created_at IS NULL OR updated_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.project_files created_at/updated_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.file_revisions WHERE created_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.file_revisions.created_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM workspace.workspace_members WHERE joined_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: workspace.workspace_members.joined_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM orchestration.agent_runs WHERE created_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: orchestration.agent_runs.created_at contains NULL';
  END IF;
  IF EXISTS (SELECT 1 FROM orchestration.run_events WHERE created_at IS NULL) THEN
    RAISE EXCEPTION 'integrity preflight failed: orchestration.run_events.created_at contains NULL';
  END IF;
END $$;

-- ---------------------------------------------------------------------------
-- 5) Timestamp consistency (safe after preflight)
-- ---------------------------------------------------------------------------
ALTER TABLE workspace.users
  ALTER COLUMN is_active SET DEFAULT true,
  ALTER COLUMN is_active SET NOT NULL,
  ALTER COLUMN created_at SET NOT NULL,
  ALTER COLUMN updated_at SET NOT NULL;

ALTER TABLE workspace.workspaces
  ALTER COLUMN created_at SET NOT NULL,
  ALTER COLUMN updated_at SET NOT NULL;

ALTER TABLE workspace.workspace_members
  ALTER COLUMN joined_at SET NOT NULL;

ALTER TABLE workspace.projects
  ALTER COLUMN created_at SET NOT NULL,
  ALTER COLUMN updated_at SET NOT NULL;

ALTER TABLE workspace.project_files
  ALTER COLUMN created_at SET NOT NULL,
  ALTER COLUMN updated_at SET NOT NULL;

ALTER TABLE workspace.file_revisions
  ALTER COLUMN created_at SET NOT NULL;

ALTER TABLE orchestration.agent_runs
  ALTER COLUMN created_at SET NOT NULL;

ALTER TABLE orchestration.run_events
  ALTER COLUMN created_at SET NOT NULL;

CREATE OR REPLACE FUNCTION workspace.tg_set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  NEW.updated_at := clock_timestamp();
  RETURN NEW;
END;
$$;

CREATE TRIGGER set_updated_at_users
BEFORE UPDATE ON workspace.users
FOR EACH ROW EXECUTE FUNCTION workspace.tg_set_updated_at();

CREATE TRIGGER set_updated_at_workspaces
BEFORE UPDATE ON workspace.workspaces
FOR EACH ROW EXECUTE FUNCTION workspace.tg_set_updated_at();

CREATE TRIGGER set_updated_at_projects
BEFORE UPDATE ON workspace.projects
FOR EACH ROW EXECUTE FUNCTION workspace.tg_set_updated_at();

CREATE TRIGGER set_updated_at_project_files
BEFORE UPDATE ON workspace.project_files
FOR EACH ROW EXECUTE FUNCTION workspace.tg_set_updated_at();

CREATE TRIGGER set_updated_at_privacy_requests
BEFORE UPDATE ON privacy.privacy_requests
FOR EACH ROW EXECUTE FUNCTION workspace.tg_set_updated_at();

ALTER TABLE orchestration.agent_runs
  ADD CONSTRAINT valid_agent_run_timestamps
  CHECK (completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at);

-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- 1) Workspace ownership integrity (deferred invariant checks)
-- ---------------------------------------------------------------------------
-- Partial unique index: at most one owner row per workspace (immediate, concurrency-safe).
-- Deferrable trigger: owner row must match workspaces.owner_id (allows atomic create/transfer).
CREATE UNIQUE INDEX uq_workspace_one_owner
  ON workspace.workspace_members (workspace_id)
  WHERE role = 'owner';

CREATE OR REPLACE FUNCTION workspace.tg_check_workspace_owner()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_bad record;
BEGIN
  -- workspace must have exactly one owner membership matching workspaces.owner_id
  SELECT w.id, w.owner_id INTO v_bad
  FROM workspace.workspaces w
  WHERE (
    SELECT count(*) FROM workspace.workspace_members m
    WHERE m.workspace_id = w.id AND m.user_id = w.owner_id AND m.role = 'owner'
  ) <> 1
  LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'workspace % must have exactly one owner membership row for owner_id %', v_bad.id, v_bad.owner_id;
  END IF;

  -- no owner-role member may disagree with workspaces.owner_id
  SELECT m.workspace_id, w.owner_id INTO v_bad
  FROM workspace.workspace_members m
  JOIN workspace.workspaces w ON w.id = m.workspace_id
  WHERE m.role = 'owner' AND m.user_id <> w.owner_id
  LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'workspace % has owner-role member not matching workspaces.owner_id %', v_bad.workspace_id, v_bad.owner_id;
  END IF;

  RETURN COALESCE(NEW, OLD);
END;
$$;

CREATE CONSTRAINT TRIGGER trg_workspaces_owner_consistency
AFTER INSERT OR UPDATE OF owner_id ON workspace.workspaces
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION workspace.tg_check_workspace_owner();

CREATE CONSTRAINT TRIGGER trg_workspace_members_owner_consistency
AFTER INSERT OR UPDATE OF role, user_id, workspace_id OR DELETE ON workspace.workspace_members
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION workspace.tg_check_workspace_owner();

-- ownership transfer helper: atomic; validates new owner is existing member.
CREATE OR REPLACE FUNCTION workspace.transfer_workspace_ownership(p_workspace_id uuid, p_new_owner_id uuid)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
  v_old_owner_id uuid;
BEGIN
  SELECT owner_id INTO v_old_owner_id FROM workspace.workspaces WHERE id = p_workspace_id FOR UPDATE;
  IF v_old_owner_id IS NULL THEN
    RAISE EXCEPTION 'workspace % not found', p_workspace_id;
  END IF;
  IF v_old_owner_id = p_new_owner_id THEN
    RETURN;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM workspace.workspace_members
    WHERE workspace_id = p_workspace_id AND user_id = p_new_owner_id
  ) THEN
    RAISE EXCEPTION 'new owner % must already be a workspace member of %', p_new_owner_id, p_workspace_id;
  END IF;

  -- demote old owner first to satisfy one-owner invariant, then promote new owner.
  UPDATE workspace.workspace_members SET role = 'admin'
  WHERE workspace_id = p_workspace_id AND user_id = v_old_owner_id AND role = 'owner';

  UPDATE workspace.workspace_members SET role = 'owner'
  WHERE workspace_id = p_workspace_id AND user_id = p_new_owner_id;

  UPDATE workspace.workspaces SET owner_id = p_new_owner_id
  WHERE id = p_workspace_id;
END;
$$;

-- ---------------------------------------------------------------------------
-- 2) Membership integrity (validate at creation; no permanent FK blocking member removal)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION workspace.tg_project_creator_must_be_member()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM workspace.workspace_members m
    WHERE m.workspace_id = NEW.workspace_id AND m.user_id = NEW.created_by
  ) THEN
    RAISE EXCEPTION 'project creator % is not a member of workspace %', NEW.created_by, NEW.workspace_id;
  END IF;
  RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER trg_projects_creator_membership
AFTER INSERT OR UPDATE OF workspace_id, created_by ON workspace.projects
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION workspace.tg_project_creator_must_be_member();

CREATE OR REPLACE FUNCTION orchestration.tg_agent_run_user_must_be_member()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_workspace_id uuid;
BEGIN
  SELECT p.workspace_id INTO v_workspace_id FROM workspace.projects p WHERE p.id = NEW.project_id;
  IF v_workspace_id IS NULL THEN
    RAISE EXCEPTION 'project % does not exist for agent run', NEW.project_id;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM workspace.workspace_members m
    WHERE m.workspace_id = v_workspace_id AND m.user_id = NEW.user_id
  ) THEN
    RAISE EXCEPTION 'agent run user % is not a member of workspace % (project %)', NEW.user_id, v_workspace_id, NEW.project_id;
  END IF;
  RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER trg_agent_runs_user_membership
AFTER INSERT OR UPDATE OF project_id, user_id ON orchestration.agent_runs
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION orchestration.tg_agent_run_user_must_be_member();

-- ---------------------------------------------------------------------------
-- 3) Cross-project integrity
-- ---------------------------------------------------------------------------
ALTER TABLE orchestration.agent_runs
  ADD CONSTRAINT uq_agent_runs_id_project UNIQUE (id, project_id);

-- run_id nullified on agent_run delete; project_id preserved (must remain NOT NULL).
ALTER TABLE build.builds
  ADD CONSTRAINT fk_build_run_same_project
  FOREIGN KEY (run_id, project_id)
  REFERENCES orchestration.agent_runs (id, project_id)
  ON DELETE SET NULL (run_id);

-- ---------------------------------------------------------------------------
-- 4) Privacy relationship integrity
-- ---------------------------------------------------------------------------
ALTER TABLE privacy.privacy_requests
  ADD CONSTRAINT uq_privacy_requests_id_user UNIQUE (id, user_id);

-- Adds user consistency (composite FK). RESTRICT preserves original
-- fk_deletion_job_request semantics (request -> deletion_jobs). Existing
-- fk_deletion_job_user (user_id -> users, RESTRICT) remains unchanged.
ALTER TABLE privacy.deletion_jobs
  ADD CONSTRAINT fk_deletion_job_request_user
  FOREIGN KEY (request_id, user_id)
  REFERENCES privacy.privacy_requests (id, user_id)
  ON DELETE RESTRICT;

-- ---------------------------------------------------------------------------
-- 6) Indexes (justified, no duplicates of existing)
-- ---------------------------------------------------------------------------
CREATE INDEX idx_workspaces_owner_id ON workspace.workspaces (owner_id);
CREATE INDEX idx_workspace_members_user_id ON workspace.workspace_members (user_id);
CREATE INDEX idx_builds_project_status_created_at ON build.builds (project_id, status, created_at DESC);
CREATE INDEX idx_agent_runs_project_created_at ON orchestration.agent_runs (project_id, created_at DESC);
CREATE INDEX idx_privacy_requests_user_status_submitted_at ON privacy.privacy_requests (user_id, status, submitted_at DESC);
CREATE INDEX idx_deletion_jobs_request_status ON privacy.deletion_jobs (request_id, status);

COMMIT;