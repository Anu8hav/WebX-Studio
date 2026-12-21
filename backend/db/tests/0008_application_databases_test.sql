-- 0008_application_databases_test.sql
-- Generated-application DB metadata: constraints, grants, RLS, lifecycle and deletion guard.
\set ON_ERROR_STOP on

BEGIN;
DELETE FROM workspace.application_databases WHERE project_id IN (
  'aaaaaaaa-2000-0000-0000-000000000001',
  'bbbbbbbb-2000-0000-0000-000000000001',
  'cccccccc-2000-0000-0000-000000000001');
DELETE FROM workspace.projects WHERE id = 'cccccccc-2000-0000-0000-000000000001';
COMMIT;

SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SET app.is_platform_admin = 'false';
BEGIN;
INSERT INTO workspace.projects (id, workspace_id, created_by, name)
  VALUES ('cccccccc-2000-0000-0000-000000000001',
          'aaaaaaaa-1000-0000-0000-000000000001',
          'aaaaaaaa-0002-0000-0000-000000000002', 'App DB deletion proof');
COMMIT;

SET ROLE site_studio_app_provisioner;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
BEGIN;
INSERT INTO workspace.application_databases
  (project_id, database_name, role_name, secret_ref, status)
VALUES
  ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_a', 'site_app_a_role', 'secret/store/app-a', 'ready'),
  ('cccccccc-2000-0000-0000-000000000001', 'site_app_c', 'site_app_c_role', 'secret/store/app-c', 'ready');
UPDATE build.builds SET sandbox_id = 'sandbox-a-0001'
  WHERE id = 'aaaaaaaa-5000-0000-0000-000000000001';
COMMIT;
RESET app.user_id;
SET app.user_id = 'bbbbbbbb-0002-0000-0000-000000000002';
BEGIN;
INSERT INTO workspace.application_databases
  (project_id, database_name, role_name, secret_ref, status)
VALUES ('bbbbbbbb-2000-0000-0000-000000000001', 'site_app_b', 'site_app_b_role', 'secret/store/app-b', 'ready');
COMMIT;
RESET ROLE;
RESET app.user_id;
RESET app.is_platform_admin;

DO $$
DECLARE
  v_role text;
  v_createdb boolean;
  v_createrole boolean;
  v_bypass boolean;
  v_super boolean;
  v_rls boolean;
  v_delete_type "char";
BEGIN
  FOREACH v_role IN ARRAY ARRAY[
    'site_studio_runtime', 'site_studio_auth', 'site_studio_worker',
    'site_studio_readonly', 'site_studio_app_provisioner']
  LOOP
    SELECT rolcreatedb, rolcreaterole, rolbypassrls, rolsuper
      INTO v_createdb, v_createrole, v_bypass, v_super FROM pg_roles WHERE rolname = v_role;
    IF v_createdb OR v_createrole OR v_bypass OR v_super THEN
      RAISE EXCEPTION 'FAIL: % has a privileged role attribute', v_role;
    END IF;
  END LOOP;

  IF NOT has_column_privilege('site_studio_runtime', 'workspace.application_databases',
       'project_id', 'SELECT')
     OR has_column_privilege('site_studio_runtime', 'workspace.application_databases',
       'secret_ref', 'SELECT')
     OR has_column_privilege('site_studio_runtime', 'workspace.application_databases',
       'project_id', 'INSERT')
     OR has_column_privilege('site_studio_runtime', 'workspace.application_databases',
       'project_id', 'UPDATE')
     OR has_column_privilege('site_studio_readonly', 'workspace.application_databases',
       'secret_ref', 'SELECT')
     OR has_table_privilege('site_studio_worker', 'workspace.application_databases', 'SELECT')
     OR has_column_privilege('site_studio_auth', 'workspace.application_databases',
       'project_id', 'SELECT')
     OR NOT has_table_privilege('site_studio_app_provisioner',
       'workspace.application_databases', 'INSERT')
     OR NOT has_table_privilege('site_studio_app_provisioner',
       'workspace.application_databases', 'UPDATE')
     OR NOT has_table_privilege('site_studio_app_provisioner',
       'workspace.application_databases', 'DELETE')
     OR NOT has_column_privilege('site_studio_app_provisioner',
       'workspace.application_databases', 'secret_ref', 'SELECT') THEN
    RAISE EXCEPTION 'FAIL: application database grants';
  END IF;

  SELECT relrowsecurity INTO v_rls FROM pg_class
    WHERE oid = 'workspace.application_databases'::regclass;
  SELECT confdeltype INTO v_delete_type FROM pg_constraint
    WHERE conname = 'application_databases_project_fkey';
  IF NOT v_rls OR v_delete_type <> 'r' THEN
    RAISE EXCEPTION 'FAIL: RLS or RESTRICT foreign key missing';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid =
       'workspace.application_databases'::regclass AND contype = 'p')
     OR (SELECT count(*) FROM pg_constraint WHERE conrelid =
       'workspace.application_databases'::regclass AND contype = 'u') <> 2
     OR NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'application_databases_status_valid')
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns
       WHERE table_schema = 'build' AND table_name = 'builds' AND column_name = 'sandbox_id')
     OR NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'builds_sandbox_id_valid') THEN
    RAISE EXCEPTION 'FAIL: application database structure';
  END IF;
  RAISE NOTICE 'PASS: application database structure, RLS and least-privilege grants';
END $$;

DO $$
BEGIN
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'Bad-Name', 'site_app_bad');
    RAISE EXCEPTION 'FAIL: invalid database name accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_bad', 'BAD-ROLE');
    RAISE EXCEPTION 'FAIL: invalid role name accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name, secret_ref)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_bad', 'site_app_bad_role', 'password=hunter2');
    RAISE EXCEPTION 'FAIL: inline credential accepted as reference';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name, status)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_bad', 'site_app_bad_role', 'paused');
    RAISE EXCEPTION 'FAIL: invalid status accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name, status)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_bad', 'site_app_bad_role', 'ready');
    RAISE EXCEPTION 'FAIL: ready state accepted without secret reference';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_a', 'site_app_dup');
    RAISE EXCEPTION 'FAIL: duplicate database name accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_dup', 'site_app_a_role');
    RAISE EXCEPTION 'FAIL: duplicate role name accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'site_app_dup', 'site_app_dup_role');
    RAISE EXCEPTION 'FAIL: duplicate project association accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    UPDATE workspace.application_databases SET status = 'pending'
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: invalid lifecycle transition accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'PASS: application database constraints and lifecycle transitions';
END $$;

SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.application_databases
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001') <> 1
     OR (SELECT count(*) FROM workspace.application_databases
      WHERE project_id = 'bbbbbbbb-2000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: runtime RLS membership';
  END IF;
  BEGIN
    PERFORM secret_ref FROM workspace.application_databases
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: runtime can read secret reference';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('cccccccc-2000-0000-0000-000000000001', 'runtime_app', 'runtime_app_role');
    RAISE EXCEPTION 'FAIL: runtime insert accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    UPDATE workspace.application_databases SET status = 'failed'
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: runtime update accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    DELETE FROM workspace.application_databases
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: runtime delete accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
RESET app.user_id;

SET ROLE site_studio_worker;
DO $$
BEGIN
  BEGIN
    PERFORM 1 FROM workspace.application_databases;
    RAISE EXCEPTION 'FAIL: worker can read application database metadata';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;

SET ROLE site_studio_app_provisioner;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  BEGIN
    INSERT INTO workspace.application_databases (project_id, database_name, role_name)
      VALUES ('bbbbbbbb-2000-0000-0000-000000000001', 'cross_app', 'cross_app_role');
    RAISE EXCEPTION 'FAIL: cross-project provisioning accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  UPDATE workspace.application_databases SET status = 'failed'
    WHERE project_id = 'bbbbbbbb-2000-0000-0000-000000000001';
  IF FOUND THEN
    RAISE EXCEPTION 'FAIL: cross-project provisioning update accepted';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM build.builds
      WHERE id = 'aaaaaaaa-5000-0000-0000-000000000001'
        AND sandbox_id = 'sandbox-a-0001') THEN
    RAISE EXCEPTION 'FAIL: sandbox reference not linked';
  END IF;
END $$;
RESET ROLE;
RESET app.user_id;

SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  BEGIN
    DELETE FROM workspace.projects WHERE id = 'cccccccc-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: project deleted before cleanup';
  EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
RESET ROLE;

SET ROLE site_studio_app_provisioner;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
UPDATE workspace.application_databases SET status = 'deleting'
  WHERE project_id = 'cccccccc-2000-0000-0000-000000000001';
UPDATE workspace.application_databases SET status = 'deleted'
  WHERE project_id = 'cccccccc-2000-0000-0000-000000000001';
DO $$
BEGIN
  BEGIN
    UPDATE workspace.application_databases SET status = 'ready'
      WHERE project_id = 'cccccccc-2000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: deleted lifecycle state is mutable';
  EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
RESET ROLE;

SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DELETE FROM workspace.projects WHERE id = 'cccccccc-2000-0000-0000-000000000001';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM workspace.projects
      WHERE id = 'cccccccc-2000-0000-0000-000000000001')
     OR EXISTS (SELECT 1 FROM workspace.application_databases
      WHERE project_id = 'cccccccc-2000-0000-0000-000000000001') THEN
    RAISE EXCEPTION 'FAIL: confirmed cleanup did not allow project deletion';
  END IF;
END $$;
RESET ROLE;
RESET app.user_id;
DO $$ BEGIN
  RAISE NOTICE 'PASS: application database isolation, cleanup guard and sandbox linkage';
END $$;
