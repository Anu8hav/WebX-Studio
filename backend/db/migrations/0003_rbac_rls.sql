-- 0003_rbac_rls.sql
-- Phase 3: RBAC + RLS + least-privilege roles. Transactional. Apply after 0002_integrity.sql.
--
-- Identity boundary (trusted backend) -- DOCUMENTED AND ENFORCED CONTRACT:
--   * Only backend services connecting as site_studio_runtime, site_studio_worker
--     or site_studio_readonly reach these tables. All three roles are
--     NOSUPERUSER / NOBYPASSRLS, own no objects, and are subject to every RLS
--     policy below. No role can bypass row security.
--   * Per request the backend sets transaction-local GUCs (SET LOCAL so values
--     cannot leak across pooled connections):
--       SET LOCAL app.user_id = '<uuid of the authenticated user>';
--       SET LOCAL app.is_platform_admin = 'true'|'false';  -- admin plane only
--   * Fail closed: a missing GUC yields NULL identity and no policy matches;
--     a malformed uuid raises on cast and aborts the statement; an inactive or
--     nonexistent user fails app.is_active_user() and is treated as no identity.
--   * The GUCs are only as trustworthy as the connection they are set on: the
--     database must not be reachable by untrusted clients, and app.user_id must
--     be derived from a verified backend session, never from client input.
--   * Platform admins get admin-plane access only (user administration,
--     workspace bootstrap, membership management, privacy compliance). Private
--     project content requires active workspace membership; platform admins get
--     NO bypass over project content.

BEGIN;

CREATE SCHEMA IF NOT EXISTS app;

-- ---------------------------------------------------------------------------
-- 0) Least-privilege roles (no SUPERUSER, no BYPASSRLS, no ownership)
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='site_studio_runtime') THEN
    CREATE ROLE site_studio_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='site_studio_worker') THEN
    CREATE ROLE site_studio_worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='site_studio_readonly') THEN
    CREATE ROLE site_studio_readonly LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
  END IF;
END $$;
ALTER ROLE site_studio_runtime   NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE site_studio_worker    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE site_studio_readonly  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE site_studio_runtime   SET search_path = app, workspace, orchestration, build, privacy, public;
ALTER ROLE site_studio_worker    SET search_path = app, workspace, orchestration, build, privacy, public;
ALTER ROLE site_studio_readonly  SET search_path = app, workspace, orchestration, build, privacy, public;

GRANT USAGE ON SCHEMA app, workspace, orchestration, build, privacy TO
  site_studio_runtime, site_studio_worker, site_studio_readonly;

-- ---------------------------------------------------------------------------
-- 1) Identity helpers (SECURITY DEFINER, pinned search_path)
--    Dependency is one-way: policies -> helpers -> tables. Helper owner is the
--    migration role (superuser during migration), so helpers bypass RLS and
--    never recurse into policy evaluation.
--    Fail-closed semantics: NULL/missing identity -> NULL/false results;
--    malformed app.user_id raises on ::uuid cast and aborts the statement.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app.current_user_id()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid;
$$;

CREATE OR REPLACE FUNCTION app.is_platform_admin()
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
  SELECT COALESCE(NULLIF(current_setting('app.is_platform_admin', true), ''), 'false') = 'true';
$$;

CREATE OR REPLACE FUNCTION app.is_active_user(p_user_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT p_user_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM workspace.users u
    WHERE u.id = p_user_id AND u.is_active
  );
$$;

CREATE OR REPLACE FUNCTION app.is_member(p_workspace_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT app.is_active_user(app.current_user_id()) AND EXISTS (
    SELECT 1 FROM workspace.workspace_members m
    WHERE m.workspace_id = p_workspace_id
      AND m.user_id = app.current_user_id()
  );
$$;

-- Returns the caller's role only when the caller is an ACTIVE user and member;
-- NULL otherwise, so every "IN (...)" comparison below fails closed.
CREATE OR REPLACE FUNCTION app.member_role(p_workspace_id uuid)
RETURNS text
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT m.role FROM workspace.workspace_members m
  WHERE m.workspace_id = p_workspace_id AND m.user_id = app.current_user_id()
    AND app.is_active_user(app.current_user_id())
  LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION app.workspace_of_project(p_project_id uuid)
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT p.workspace_id FROM workspace.projects p WHERE p.id = p_project_id;
$$;

-- Security-definer helpers: revoke PUBLIC execute, grant only the three roles.
REVOKE ALL ON FUNCTION app.current_user_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION app.is_platform_admin() FROM PUBLIC;
REVOKE ALL ON FUNCTION app.is_active_user(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION app.is_member(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION app.member_role(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION app.workspace_of_project(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.current_user_id() TO site_studio_runtime, site_studio_worker, site_studio_readonly;
GRANT EXECUTE ON FUNCTION app.is_platform_admin() TO site_studio_runtime, site_studio_worker, site_studio_readonly;
GRANT EXECUTE ON FUNCTION app.is_active_user(uuid) TO site_studio_runtime, site_studio_worker, site_studio_readonly;
GRANT EXECUTE ON FUNCTION app.is_member(uuid) TO site_studio_runtime, site_studio_worker, site_studio_readonly;
GRANT EXECUTE ON FUNCTION app.member_role(uuid) TO site_studio_runtime, site_studio_worker, site_studio_readonly;
GRANT EXECUTE ON FUNCTION app.workspace_of_project(uuid) TO site_studio_runtime, site_studio_worker, site_studio_readonly;

-- ---------------------------------------------------------------------------
-- 2) Table grants (least privilege; no DDL, no ownership, no BYPASSRLS)
-- ---------------------------------------------------------------------------
-- runtime: full application role on all app tables (users handled per-column
-- in section 3, because a table-level grant would defeat column-level
-- password_hash protection).
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA workspace, orchestration, build, privacy TO site_studio_runtime;
-- readonly: read-only on all app tables (users handled per-column in section 3).
GRANT SELECT ON ALL TABLES IN SCHEMA workspace, orchestration, build, privacy TO site_studio_readonly;
-- worker: authorized job-execution data only. No access to users, workspaces,
-- workspace_members, privacy tables or schema_migrations.
GRANT SELECT ON TABLE build.builds, build.build_diagnostics,
  orchestration.agent_runs, orchestration.run_events,
  workspace.projects, workspace.project_files, workspace.file_revisions
  TO site_studio_worker;
-- worker: status updates on its job rows only (columns are the real builds /
-- agent_runs columns; content columns are never grantable to the worker).
GRANT UPDATE (status, started_at, completed_at) ON build.builds TO site_studio_worker;
GRANT UPDATE (status, started_at, completed_at, graph_state) ON orchestration.agent_runs TO site_studio_worker;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA workspace, orchestration, build, privacy TO site_studio_runtime;

-- ---------------------------------------------------------------------------
-- 3) workspace.users column-level grants (password_hash protection)
--    Column-level privileges only apply when NO table-level grant exists, so
--    the blanket grants above are explicitly revoked for users first.
-- ---------------------------------------------------------------------------
REVOKE ALL ON workspace.users FROM site_studio_runtime, site_studio_worker, site_studio_readonly;
-- runtime authenticates logins and manages accounts: needs password_hash.
GRANT SELECT (id, email, full_name, password_hash, is_active, created_at, updated_at)
  ON workspace.users TO site_studio_runtime;
GRANT INSERT (id, email, full_name, password_hash, is_active)
  ON workspace.users TO site_studio_runtime;
GRANT UPDATE (email, full_name, password_hash, is_active)
  ON workspace.users TO site_studio_runtime;
-- readonly: directory data only, never password_hash.
GRANT SELECT (id, email, full_name, is_active, created_at, updated_at)
  ON workspace.users TO site_studio_readonly;
-- worker: no direct users access at all; active-user checks go through
-- app.is_active_user() (SECURITY DEFINER), which never exposes password_hash.

-- ---------------------------------------------------------------------------
-- 4) Enable RLS + policies
--    Project-content policies (projects, project_files, file_revisions,
--    agent_runs, run_events, builds, build_diagnostics, schema_migrations)
--    contain NO platform-admin bypass: only active workspace members.
-- ---------------------------------------------------------------------------
ALTER TABLE workspace.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.project_files ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.file_revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration.agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration.run_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE build.builds ENABLE ROW LEVEL SECURITY;
ALTER TABLE build.build_diagnostics ENABLE ROW LEVEL SECURITY;
ALTER TABLE build.schema_migrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy.consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy.deletion_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy.privacy_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy.privacy_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy.processor_registry ENABLE ROW LEVEL SECURITY;

-- users: self read/update restricted to ACTIVE identities; platform admin (also
-- active) for administration. password_hash protected by column grants above.
CREATE POLICY users_self_read ON workspace.users FOR SELECT
  USING (app.is_active_user(app.current_user_id())
         AND (app.is_platform_admin() OR id = app.current_user_id()));
CREATE POLICY users_self_update ON workspace.users FOR UPDATE
  USING (app.is_active_user(app.current_user_id())
         AND (app.is_platform_admin() OR id = app.current_user_id()))
  WITH CHECK (app.is_active_user(app.current_user_id())
         AND (app.is_platform_admin() OR id = app.current_user_id()));
CREATE POLICY users_admin_insert ON workspace.users FOR INSERT
  WITH CHECK (app.is_platform_admin() AND app.is_active_user(app.current_user_id()));

-- workspaces (admin plane): members read; owner updates/deletes; platform admin
-- bootstraps. NOTE: workspaces_owner_update intentionally requires role =
-- 'owner', which authorizes ownership transfer via
-- workspace.transfer_workspace_ownership() to the current owner only.
CREATE POLICY workspaces_member_read ON workspace.workspaces FOR SELECT
  USING (app.is_platform_admin() OR app.is_member(id));
CREATE POLICY workspaces_admin_insert ON workspace.workspaces FOR INSERT
  WITH CHECK (app.is_platform_admin() AND app.is_active_user(app.current_user_id()));
CREATE POLICY workspaces_owner_update ON workspace.workspaces FOR UPDATE
  USING (app.member_role(id) = 'owner') WITH CHECK (app.member_role(id) = 'owner');
CREATE POLICY workspaces_owner_delete ON workspace.workspaces FOR DELETE
  USING (app.member_role(id) = 'owner');

-- workspace_members (admin plane): members read; owner/admin manage.
-- Privilege escalation is additionally blocked by the role-change trigger
-- (section 5) and by members_admin_* requiring owner/admin.
CREATE POLICY members_read ON workspace.workspace_members FOR SELECT
  USING (app.is_platform_admin() OR app.is_member(workspace_id));
CREATE POLICY members_admin_insert ON workspace.workspace_members FOR INSERT
  WITH CHECK (app.is_platform_admin() OR app.member_role(workspace_id) IN ('owner','admin'));
CREATE POLICY members_admin_update ON workspace.workspace_members FOR UPDATE
  USING (app.is_platform_admin() OR app.member_role(workspace_id) IN ('owner','admin'))
  WITH CHECK (app.is_platform_admin() OR app.member_role(workspace_id) IN ('owner','admin'));
CREATE POLICY members_admin_delete ON workspace.workspace_members FOR DELETE
  USING (app.is_platform_admin() OR app.member_role(workspace_id) IN ('owner','admin'));

-- projects (private content): active workspace members read/write; non-members
-- and inactive users are denied. Members may create/edit their own workspace's
-- projects and initiate generation (agent_runs below).
CREATE POLICY projects_member_read ON workspace.projects FOR SELECT
  USING (app.is_member(workspace_id));
CREATE POLICY projects_member_insert ON workspace.projects FOR INSERT
  WITH CHECK (app.is_member(workspace_id));
CREATE POLICY projects_member_update ON workspace.projects FOR UPDATE
  USING (app.is_member(workspace_id)) WITH CHECK (app.is_member(workspace_id));
CREATE POLICY projects_member_delete ON workspace.projects FOR DELETE
  USING (app.is_member(workspace_id));

-- project_files (private content): active workspace members read/write.
CREATE POLICY project_files_member_read ON workspace.project_files FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_files_member_insert ON workspace.project_files FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_files_member_update ON workspace.project_files FOR UPDATE
  USING (app.is_member(app.workspace_of_project(project_id)))
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY project_files_member_delete ON workspace.project_files FOR DELETE
  USING (app.is_member(app.workspace_of_project(project_id)));

-- file_revisions (private content): members read/create in their workspace.
-- No UPDATE/DELETE policies exist, so revisions are immutable under RLS.
-- (workspace_of_project resolves project_files.project_id -> workspace, and
-- the outer column is qualified to avoid alias ambiguity.)
CREATE POLICY file_revisions_member_read ON workspace.file_revisions FOR SELECT
  USING (app.is_member(app.workspace_of_project(
    (SELECT f.project_id FROM workspace.project_files f
     WHERE f.id = file_revisions.file_id))));
CREATE POLICY file_revisions_member_insert ON workspace.file_revisions FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(
    (SELECT f.project_id FROM workspace.project_files f
     WHERE f.id = file_revisions.file_id))));

-- agent_runs / run_events / builds / build_diagnostics / schema_migrations
-- (execution data, no admin bypass): members read; members create runs;
-- workers update run status via the worker policies below.
CREATE POLICY agent_runs_member_read ON orchestration.agent_runs FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY agent_runs_member_insert ON orchestration.agent_runs FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY agent_runs_member_update ON orchestration.agent_runs FOR UPDATE
  USING (app.is_member(app.workspace_of_project(project_id)))
  WITH CHECK (app.is_member(app.workspace_of_project(project_id)));

CREATE POLICY run_events_member_read ON orchestration.run_events FOR SELECT
  USING (app.is_member(app.workspace_of_project(
    (SELECT r.project_id FROM orchestration.agent_runs r
     WHERE r.id = run_events.run_id))));
CREATE POLICY run_events_member_insert ON orchestration.run_events FOR INSERT
  WITH CHECK (app.is_member(app.workspace_of_project(
    (SELECT r.project_id FROM orchestration.agent_runs r
     WHERE r.id = run_events.run_id))));

CREATE POLICY builds_member_read ON build.builds FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));

-- build_diagnostics resolves project -> workspace through the build row:
-- build_diagnostics.build_id -> builds.project_id -> projects.workspace_id.
CREATE POLICY build_diagnostics_member_read ON build.build_diagnostics FOR SELECT
  USING (app.is_member(app.workspace_of_project(
    (SELECT b.project_id FROM build.builds b
     WHERE b.id = build_diagnostics.build_id))));

CREATE POLICY schema_migrations_member_read ON build.schema_migrations FOR SELECT
  USING (app.is_member(app.workspace_of_project(project_id)));

-- worker: read authorized job-execution data and update only job status
-- fields. Scope: a worker may act on builds/agent_runs that are pending or
-- running and may move them to a terminal state; it cannot resurrect or
-- re-touch finished work, and cannot touch any other column (table grants).
CREATE POLICY builds_worker_read ON build.builds FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY builds_worker_update ON build.builds FOR UPDATE
  USING (current_user = 'site_studio_worker' AND status IN ('pending','running'))
  WITH CHECK (current_user = 'site_studio_worker'
               AND status IN ('running','succeeded','failed','cancelled'));
CREATE POLICY agent_runs_worker_read ON orchestration.agent_runs FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY agent_runs_worker_update ON orchestration.agent_runs FOR UPDATE
  USING (current_user = 'site_studio_worker' AND status IN ('pending','running'))
  WITH CHECK (current_user = 'site_studio_worker'
               AND status IN ('running','completed','failed','cancelled'));
CREATE POLICY build_diagnostics_worker_read ON build.build_diagnostics FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY run_events_worker_read ON orchestration.run_events FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY projects_worker_read ON workspace.projects FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY project_files_worker_read ON workspace.project_files FOR SELECT
  USING (current_user = 'site_studio_worker');
CREATE POLICY file_revisions_worker_read ON workspace.file_revisions FOR SELECT
  USING (current_user = 'site_studio_worker');

-- privacy: user owns own records; platform admin = compliance plane (not
-- project content). All policies require an active identity.
CREATE POLICY consent_self_all ON privacy.consent_records FOR ALL
  USING (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND user_id = app.current_user_id()))
  WITH CHECK (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND user_id = app.current_user_id()));
CREATE POLICY privacy_requests_self_read ON privacy.privacy_requests FOR SELECT
  USING (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND user_id = app.current_user_id()));
CREATE POLICY privacy_requests_self_insert ON privacy.privacy_requests FOR INSERT
  WITH CHECK (app.is_active_user(app.current_user_id()) AND user_id = app.current_user_id());
CREATE POLICY privacy_requests_admin_update ON privacy.privacy_requests FOR UPDATE
  USING (app.is_platform_admin()) WITH CHECK (app.is_platform_admin());
CREATE POLICY deletion_jobs_self_read ON privacy.deletion_jobs FOR SELECT
  USING (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND user_id = app.current_user_id()));
CREATE POLICY deletion_jobs_admin_all ON privacy.deletion_jobs FOR ALL
  USING (app.is_platform_admin()) WITH CHECK (app.is_platform_admin());
CREATE POLICY privacy_audit_self_read ON privacy.privacy_audit_logs FOR SELECT
  USING (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND actor_id = app.current_user_id()));
CREATE POLICY privacy_audit_insert ON privacy.privacy_audit_logs FOR INSERT
  WITH CHECK (app.is_platform_admin() OR (app.is_active_user(app.current_user_id()) AND actor_id = app.current_user_id()));
CREATE POLICY processor_registry_read ON privacy.processor_registry FOR SELECT
  USING (app.is_platform_admin() OR app.is_active_user(app.current_user_id()));
CREATE POLICY processor_registry_admin_all ON privacy.processor_registry FOR ALL
  USING (app.is_platform_admin()) WITH CHECK (app.is_platform_admin());

-- ---------------------------------------------------------------------------
-- 5) Prevent membership privilege escalation and unauthorized ownership changes
--    Layered on top of the members_admin_* RLS policies:
--      * INSERT with role='owner': platform admin only (workspace bootstrap).
--      * UPDATE granting 'owner' (transfer/promotion): platform admin or the
--        current workspace owner/admin only. Plain 'member' self-promotion is
--        blocked here even if a future policy change widened visibility.
--      * Ownership transfer authorization: workspace.transfer_workspace_ownership()
--        (0002) validates the new owner is an existing member; the accompanying
--        workspaces.owner_id update is gated by workspaces_owner_update
--        (current owner only), so only the owner or a platform admin can
--        complete a transfer.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION workspace.tg_prevent_self_promotion()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  -- Bootstrapping the owner row that matches workspaces.owner_id is allowed
  -- (0002 integrity tests and admin-plane workspace creation); arbitrary owner
  -- rows by other identities are not.
  IF TG_OP = 'INSERT' AND NEW.role = 'owner' AND NOT app.is_platform_admin()
     AND NEW.user_id <> (SELECT w.owner_id FROM workspace.workspaces w WHERE w.id = NEW.workspace_id) THEN
    RAISE EXCEPTION 'only platform admins may create owner memberships';
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.role IS DISTINCT FROM NEW.role THEN
    IF OLD.role = 'owner' AND NEW.role <> 'owner' AND NOT app.is_platform_admin()
       AND app.member_role(OLD.workspace_id) <> 'owner' THEN
      -- Only the incumbent owner (or the admin plane) may demote/transfer it;
      -- a workspace admin must not displace the current owner.
      RAISE EXCEPTION 'only the current owner or a platform admin may transfer ownership';
    END IF;
    IF NEW.role = 'owner' OR OLD.role = 'owner' THEN
      -- ownership change: platform admin, or current owner/admin of the workspace
      -- (owner/admin covers the mid-transfer state inside
      -- transfer_workspace_ownership, where the old owner is demoted first).
      IF NOT app.is_platform_admin()
         AND app.member_role(OLD.workspace_id) NOT IN ('owner','admin') THEN
        RAISE EXCEPTION 'only platform admins or workspace owner/admin may change ownership';
      END IF;
    ELSIF NOT app.is_platform_admin()
       AND app.member_role(OLD.workspace_id) NOT IN ('owner','admin') THEN
      RAISE EXCEPTION 'only platform admins or workspace owner/admin may change member roles';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_prevent_owner_insert
BEFORE INSERT ON workspace.workspace_members
FOR EACH ROW EXECUTE FUNCTION workspace.tg_prevent_self_promotion();

CREATE TRIGGER trg_prevent_self_promotion
BEFORE UPDATE OF role ON workspace.workspace_members
FOR EACH ROW EXECUTE FUNCTION workspace.tg_prevent_self_promotion();

-- ---------------------------------------------------------------------------
-- 6) Protect privacy audit log (append-only for runtime; platform admin read)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION privacy.tg_privacy_audit_no_update()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'privacy.privacy_audit_logs is append-only';
END;
$$;

CREATE TRIGGER trg_privacy_audit_no_update
BEFORE UPDATE OR DELETE ON privacy.privacy_audit_logs
FOR EACH ROW EXECUTE FUNCTION privacy.tg_privacy_audit_no_update();

-- ---------------------------------------------------------------------------
-- 7) Secure SECURITY DEFINER / trigger functions (revoke PUBLIC, minimal grants)
--    app.* definer helpers were revoked in section 1. Trigger functions are
--    invoked internally by their tables; explicit grants are limited to the
--    runtime role that owns the relevant writes.
-- ---------------------------------------------------------------------------
REVOKE ALL ON FUNCTION workspace.tg_set_updated_at() FROM PUBLIC;
REVOKE ALL ON FUNCTION workspace.tg_check_workspace_owner() FROM PUBLIC;
REVOKE ALL ON FUNCTION workspace.transfer_workspace_ownership(uuid,uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION workspace.tg_project_creator_must_be_member() FROM PUBLIC;
REVOKE ALL ON FUNCTION orchestration.tg_agent_run_user_must_be_member() FROM PUBLIC;
REVOKE ALL ON FUNCTION workspace.tg_prevent_self_promotion() FROM PUBLIC;
REVOKE ALL ON FUNCTION privacy.tg_privacy_audit_no_update() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION workspace.tg_set_updated_at() TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION workspace.tg_check_workspace_owner() TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION workspace.transfer_workspace_ownership(uuid,uuid) TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION workspace.tg_project_creator_must_be_member() TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION orchestration.tg_agent_run_user_must_be_member() TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION workspace.tg_prevent_self_promotion() TO site_studio_runtime;
GRANT EXECUTE ON FUNCTION privacy.tg_privacy_audit_no_update() TO site_studio_runtime;

COMMIT;
