-- Phase 5: separate credential interface and login-bound worker job scope.
BEGIN;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'site_studio_auth') THEN
    CREATE ROLE site_studio_auth LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
END;
$$;
ALTER ROLE site_studio_auth NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
GRANT USAGE ON SCHEMA app TO site_studio_auth;

-- Remove column privileges too: table-level REVOKE alone does not remove them.
REVOKE SELECT (password_hash), INSERT (password_hash), UPDATE (password_hash)
  ON workspace.users FROM site_studio_runtime, site_studio_readonly, site_studio_worker;

-- The auth service verifies the returned hash using an established password library.
-- It cannot enumerate users or query application tables directly.
CREATE FUNCTION app.auth_lookup(p_email text)
RETURNS TABLE(user_id uuid, password_hash text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT u.id, u.password_hash FROM workspace.users u
  WHERE u.email = p_email AND u.is_active AND u.erased_at IS NULL
    AND u.password_hash IS NOT NULL;
$$;
CREATE FUNCTION app.auth_set_password(p_user uuid, p_hash text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF NULLIF(btrim(p_hash), '') IS NULL THEN
    RAISE EXCEPTION 'encoded password hash required' USING ERRCODE = '22023';
  END IF;
  UPDATE workspace.users SET password_hash = p_hash
    WHERE id = p_user AND is_active AND erased_at IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'active account required' USING ERRCODE = '22023'; END IF;
END;
$$;
REVOKE ALL ON FUNCTION app.auth_lookup(text), app.auth_set_password(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.auth_lookup(text), app.auth_set_password(uuid,text) TO site_studio_auth;

ALTER TABLE orchestration.agent_runs ADD COLUMN worker_login name;
ALTER TABLE build.builds ADD COLUMN worker_login name;
-- Existing jobs deliberately remain unassigned and inaccessible to workers.
-- Assignment cannot be forged through runtime's former blanket row privileges.
REVOKE INSERT, UPDATE ON orchestration.agent_runs, build.builds FROM site_studio_runtime;
GRANT INSERT (id, project_id, user_id, prompt, status, graph_state, started_at, completed_at, created_at),
  UPDATE (project_id, user_id, prompt, status, graph_state, started_at, completed_at)
  ON orchestration.agent_runs TO site_studio_runtime;
GRANT INSERT (id, project_id, run_id, status, preview_url, started_at, completed_at, created_at),
  UPDATE (project_id, run_id, status, preview_url, started_at, completed_at)
  ON build.builds TO site_studio_runtime;

CREATE FUNCTION app.assign_worker_job(p_kind text, p_job uuid, p_worker name)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_project uuid;
BEGIN
  IF NOT app.is_active_user(app.current_user_id()) THEN
    RAISE EXCEPTION 'active dispatcher required' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles
    WHERE rolname = p_worker AND rolcanlogin AND NOT rolsuper AND NOT rolbypassrls
      AND pg_catalog.pg_has_role(oid, 'site_studio_worker', 'MEMBER')) THEN
    RAISE EXCEPTION 'restricted worker login required' USING ERRCODE = '22023';
  END IF;
  IF p_kind = 'run' THEN
    SELECT project_id INTO v_project FROM orchestration.agent_runs
      WHERE id = p_job AND status IN ('pending', 'running') FOR UPDATE;
  ELSIF p_kind = 'build' THEN
    SELECT project_id INTO v_project FROM build.builds
      WHERE id = p_job AND status IN ('pending', 'running') FOR UPDATE;
  ELSE
    RAISE EXCEPTION 'run or build required' USING ERRCODE = '22023';
  END IF;
  IF v_project IS NULL OR NOT app.is_member(app.workspace_of_project(v_project)) THEN
    RAISE EXCEPTION 'live job in dispatchers workspace required' USING ERRCODE = '42501';
  END IF;
  IF p_kind = 'run' THEN
    UPDATE orchestration.agent_runs SET worker_login = p_worker WHERE id = p_job;
  ELSE
    UPDATE build.builds SET worker_login = p_worker WHERE id = p_job;
  END IF;
END;
$$;

CREATE FUNCTION app.worker_job_id()
RETURNS uuid LANGUAGE sql STABLE SET search_path = '' AS $$
  SELECT NULLIF(current_setting('app.job_id', true), '')::uuid;
$$;
CREATE FUNCTION app.worker_project()
RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT r.project_id FROM orchestration.agent_runs r
    WHERE current_setting('app.job_kind', true) = 'run' AND r.id = app.worker_job_id()
      AND r.worker_login = session_user AND r.status IN ('pending', 'running')
      AND pg_catalog.pg_has_role(session_user, 'site_studio_worker', 'MEMBER')
  UNION ALL
  SELECT b.project_id FROM build.builds b
    WHERE current_setting('app.job_kind', true) = 'build' AND b.id = app.worker_job_id()
      AND b.worker_login = session_user AND b.status IN ('pending', 'running')
      AND pg_catalog.pg_has_role(session_user, 'site_studio_worker', 'MEMBER');
$$;
REVOKE ALL ON FUNCTION app.assign_worker_job(text,uuid,name), app.worker_job_id(),
  app.worker_project() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.assign_worker_job(text,uuid,name) TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION app.worker_job_id(), app.worker_project() TO site_studio_worker;

DROP POLICY builds_worker_read ON build.builds;
DROP POLICY builds_worker_update ON build.builds;
DROP POLICY agent_runs_worker_read ON orchestration.agent_runs;
DROP POLICY agent_runs_worker_update ON orchestration.agent_runs;
DROP POLICY build_diagnostics_worker_read ON build.build_diagnostics;
DROP POLICY run_events_worker_read ON orchestration.run_events;
DROP POLICY projects_worker_read ON workspace.projects;
DROP POLICY project_files_worker_read ON workspace.project_files;
DROP POLICY file_revisions_worker_read ON workspace.file_revisions;

-- Restrictive policies are essential: workers can set arbitrary user/admin GUCs.
-- They must not gain the independent, permissive member-policy path.
CREATE POLICY worker_build_scope ON build.builds AS RESTRICTIVE TO site_studio_worker
  USING (current_setting('app.job_kind', true) = 'build' AND id = app.worker_job_id()
    AND project_id = app.worker_project())
  WITH CHECK (current_setting('app.job_kind', true) = 'build' AND id = app.worker_job_id()
    AND project_id = app.worker_project());
CREATE POLICY builds_worker_read ON build.builds FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY builds_worker_update ON build.builds FOR UPDATE TO site_studio_worker
  USING (status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'succeeded', 'failed', 'cancelled'));
CREATE POLICY worker_build_transition ON build.builds AS RESTRICTIVE FOR UPDATE TO site_studio_worker
  USING (status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'succeeded', 'failed', 'cancelled'));

CREATE POLICY worker_run_scope ON orchestration.agent_runs AS RESTRICTIVE TO site_studio_worker
  USING (project_id = app.worker_project() AND
    ((current_setting('app.job_kind', true) = 'run' AND id = app.worker_job_id()) OR
     (current_setting('app.job_kind', true) = 'build' AND id = (
       SELECT b.run_id FROM build.builds b WHERE b.id = app.worker_job_id()))))
  WITH CHECK (current_setting('app.job_kind', true) = 'run' AND id = app.worker_job_id()
    AND project_id = app.worker_project());
CREATE POLICY agent_runs_worker_read ON orchestration.agent_runs FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY agent_runs_worker_update ON orchestration.agent_runs FOR UPDATE TO site_studio_worker
  USING (current_setting('app.job_kind', true) = 'run' AND status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'completed', 'failed', 'cancelled'));
CREATE POLICY worker_run_transition ON orchestration.agent_runs AS RESTRICTIVE FOR UPDATE TO site_studio_worker
  USING (current_setting('app.job_kind', true) = 'run' AND status IN ('pending', 'running'))
  WITH CHECK (status IN ('running', 'completed', 'failed', 'cancelled'));

CREATE POLICY worker_project_scope ON workspace.projects AS RESTRICTIVE TO site_studio_worker
  USING (id = app.worker_project());
CREATE POLICY projects_worker_read ON workspace.projects FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY worker_file_scope ON workspace.project_files AS RESTRICTIVE TO site_studio_worker
  USING (project_id = app.worker_project());
CREATE POLICY project_files_worker_read ON workspace.project_files FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY worker_revision_scope ON workspace.file_revisions AS RESTRICTIVE TO site_studio_worker
  USING (file_id IN (SELECT f.id FROM workspace.project_files f WHERE f.project_id = app.worker_project()));
CREATE POLICY file_revisions_worker_read ON workspace.file_revisions FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY worker_event_scope ON orchestration.run_events AS RESTRICTIVE TO site_studio_worker
  USING (run_id IN (SELECT r.id FROM orchestration.agent_runs r WHERE r.project_id = app.worker_project()));
CREATE POLICY run_events_worker_read ON orchestration.run_events FOR SELECT TO site_studio_worker USING (true);
CREATE POLICY worker_diagnostic_scope ON build.build_diagnostics AS RESTRICTIVE TO site_studio_worker
  USING (build_id IN (SELECT b.id FROM build.builds b WHERE b.project_id = app.worker_project()));
CREATE POLICY build_diagnostics_worker_read ON build.build_diagnostics FOR SELECT TO site_studio_worker USING (true);

COMMIT;
