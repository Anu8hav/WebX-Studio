-- 0003_rbac_rls_test.sql
-- Phase 3 RBAC/RLS regressions updated for the final 0001-0005 security contract.
-- All permission checks run under real non-owner, non-superuser roles
-- (site_studio_runtime / site_studio_worker / site_studio_readonly).
-- Expected failures are caught inside DO blocks; unexpected success raises.
\set ON_ERROR_STOP on

-- Fixed identities (stable cleanup between runs)

-- Cleanup (one transaction so deferred owner-consistency triggers see the
-- whole change at commit).
BEGIN;
DELETE FROM build.builds WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM orchestration.agent_runs WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM workspace.file_revisions WHERE file_id IN ('aaaaaaaa-3000-0000-0000-000000000001', 'bbbbbbbb-3000-0000-0000-000000000001');
DELETE FROM workspace.project_files WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM workspace.projects WHERE id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM workspace.workspace_members WHERE workspace_id IN ('aaaaaaaa-1000-0000-0000-000000000001', 'bbbbbbbb-1000-0000-0000-000000000001');
DELETE FROM workspace.workspaces WHERE id IN ('aaaaaaaa-1000-0000-0000-000000000001', 'bbbbbbbb-1000-0000-0000-000000000001');
DELETE FROM workspace.users WHERE id IN ('aaaaaaaa-0001-0000-0000-000000000001', 'aaaaaaaa-0002-0000-0000-000000000002', 'aaaaaaaa-0003-0000-0000-000000000003', 'aaaaaaaa-0004-0000-0000-000000000004', 'bbbbbbbb-0001-0000-0000-000000000001', 'bbbbbbbb-0002-0000-0000-000000000002');
COMMIT;

-- Fixture bootstrap. Owner membership creation is admin-plane only, so set
-- the trusted GUC explicitly while loading data (superuser bypasses RLS).
SET app.is_platform_admin = 'true';
BEGIN;
INSERT INTO workspace.users (id,email,full_name,password_hash,is_active) VALUES
  ('aaaaaaaa-0001-0000-0000-000000000001','owner_a@example.test','Owner A','hash-a',true),
  ('aaaaaaaa-0002-0000-0000-000000000002','member_a@example.test','Member A','hash-m',true),
  ('aaaaaaaa-0003-0000-0000-000000000003','admin_a@example.test','Admin A','hash-ad',true),
  ('aaaaaaaa-0004-0000-0000-000000000004','inactive_a@example.test','Inactive A','hash-i',false),
  ('bbbbbbbb-0001-0000-0000-000000000001','owner_b@example.test','Owner B','hash-b',true),
  ('bbbbbbbb-0002-0000-0000-000000000002','member_b@example.test','Member B','hash-mb',true);
INSERT INTO workspace.workspaces (id,name,owner_id) VALUES
  ('aaaaaaaa-1000-0000-0000-000000000001','WS-A','aaaaaaaa-0001-0000-0000-000000000001'), ('bbbbbbbb-1000-0000-0000-000000000001','WS-B','bbbbbbbb-0001-0000-0000-000000000001');
INSERT INTO workspace.workspace_members (workspace_id,user_id,role) VALUES
  ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0001-0000-0000-000000000001','owner'), ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0003-0000-0000-000000000003','admin'),
  ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','member'), ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0004-0000-0000-000000000004','member'),
  ('bbbbbbbb-1000-0000-0000-000000000001','bbbbbbbb-0001-0000-0000-000000000001','owner'), ('bbbbbbbb-1000-0000-0000-000000000001','bbbbbbbb-0002-0000-0000-000000000002','member');
INSERT INTO workspace.projects (id,workspace_id,created_by,name) VALUES
  ('aaaaaaaa-2000-0000-0000-000000000001','aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','Project A'),
  ('bbbbbbbb-2000-0000-0000-000000000001','bbbbbbbb-1000-0000-0000-000000000001','bbbbbbbb-0002-0000-0000-000000000002','Project B');
INSERT INTO workspace.project_files (id,project_id,file_path,content) VALUES
  ('aaaaaaaa-3000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001','a.txt','v1'), ('bbbbbbbb-3000-0000-0000-000000000001','bbbbbbbb-2000-0000-0000-000000000001','b.txt','v1');
INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status)
  VALUES ('aaaaaaaa-4000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','generate','pending');
INSERT INTO build.builds (id,project_id,run_id,status)
  VALUES ('aaaaaaaa-5000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001','aaaaaaaa-4000-0000-0000-000000000001','pending');
COMMIT;
RESET app.is_platform_admin;

-- 1) Authorized member writes in own workspace (create/edit projects, files,
--    revisions; initiate generation).
SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  INSERT INTO workspace.projects (workspace_id,created_by,name)
    VALUES ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','Member created');
  UPDATE workspace.projects SET description='edited' WHERE id='aaaaaaaa-2000-0000-0000-000000000001';
  IF NOT FOUND THEN RAISE EXCEPTION 'FAIL: member cannot edit own project'; END IF;
  UPDATE workspace.project_files SET content='v2' WHERE id='aaaaaaaa-3000-0000-0000-000000000001';
  IF NOT FOUND THEN RAISE EXCEPTION 'FAIL: member cannot edit own file'; END IF;
  INSERT INTO workspace.file_revisions (file_id,revision_number,content,created_by)
    VALUES ('aaaaaaaa-3000-0000-0000-000000000001',1,'v2','aaaaaaaa-0002-0000-0000-000000000002');
  INSERT INTO orchestration.agent_runs (project_id,user_id,prompt)
    VALUES ('aaaaaaaa-2000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','member generation');
  RAISE NOTICE 'PASS: authorized member writes and generation';
END $$;
RESET ROLE;
RESET app.user_id;

-- 2) Cross-workspace CRUD denial (member of WS-B against WS-A).
SET ROLE site_studio_runtime;
SET app.user_id = 'bbbbbbbb-0002-0000-0000-000000000002';
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE workspace_id='aaaaaaaa-1000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: cross-workspace project read';
  END IF;
  IF (SELECT count(*) FROM workspace.project_files WHERE id='aaaaaaaa-3000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: cross-workspace file read';
  END IF;
  UPDATE workspace.project_files SET content='hacked' WHERE id='aaaaaaaa-3000-0000-0000-000000000001';
  IF FOUND THEN RAISE EXCEPTION 'FAIL: cross-workspace file update'; END IF;
  DELETE FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001';
  IF FOUND THEN RAISE EXCEPTION 'FAIL: cross-workspace project delete'; END IF;
  BEGIN
    INSERT INTO workspace.projects (workspace_id,created_by,name)
      VALUES ('aaaaaaaa-1000-0000-0000-000000000001','bbbbbbbb-0002-0000-0000-000000000002','Bad');
    RAISE EXCEPTION 'FAIL: cross-workspace project insert';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  IF (SELECT count(*) FROM workspace.projects WHERE workspace_id='bbbbbbbb-1000-0000-0000-000000000001') <> 1 THEN
    RAISE EXCEPTION 'FAIL: own-workspace read broken';
  END IF;
  RAISE NOTICE 'PASS: cross-workspace CRUD denial';
END $$;
RESET ROLE;
RESET app.user_id;

-- 3) Privilege escalation and unauthorized ownership transfer.
SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  UPDATE workspace.workspace_members SET role='admin' WHERE user_id='aaaaaaaa-0002-0000-0000-000000000002';
  IF FOUND THEN RAISE EXCEPTION 'FAIL: member self-promotion'; END IF;
  BEGIN
    INSERT INTO workspace.workspace_members (workspace_id,user_id,role)
      VALUES ('aaaaaaaa-1000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002','admin');
    RAISE EXCEPTION 'FAIL: privileged membership insert';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    PERFORM workspace.transfer_workspace_ownership('aaaaaaaa-1000-0000-0000-000000000001', 'aaaaaaaa-0002-0000-0000-000000000002');
    RAISE EXCEPTION 'FAIL: member ownership transfer accepted';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'FAIL:%' THEN RAISE; END IF; -- RLS/trigger denial expected
  END;
  IF (SELECT owner_id FROM workspace.workspaces WHERE id='aaaaaaaa-1000-0000-0000-000000000001') <> 'aaaaaaaa-0001-0000-0000-000000000001' THEN
    RAISE EXCEPTION 'FAIL: ownership changed by member';
  END IF;
  RAISE NOTICE 'PASS: member escalation/transfer denial';
END $$;
SET app.user_id = 'aaaaaaaa-0003-0000-0000-000000000003';
DO $$
BEGIN
  BEGIN
    PERFORM workspace.transfer_workspace_ownership('aaaaaaaa-1000-0000-0000-000000000001', 'aaaaaaaa-0003-0000-0000-000000000003');
    RAISE EXCEPTION 'FAIL: admin displacement of owner accepted';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'FAIL:%' THEN RAISE; END IF; -- RLS/trigger denial expected
  END;
  IF (SELECT owner_id FROM workspace.workspaces WHERE id='aaaaaaaa-1000-0000-0000-000000000001') <> 'aaaaaaaa-0001-0000-0000-000000000001' THEN
    RAISE EXCEPTION 'FAIL: ownership changed by admin';
  END IF;
  RAISE NOTICE 'PASS: admin cannot displace current owner';
END $$;
RESET ROLE;
RESET app.user_id;

-- Platform admin also cannot complete a transfer: workspaces.owner_id UPDATE
-- requires the current owner; ROLLBACK avoids the deferred invariant error.
BEGIN;
SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SET app.is_platform_admin = 'true';
DO $$
BEGIN
  BEGIN
    PERFORM workspace.transfer_workspace_ownership('aaaaaaaa-1000-0000-0000-000000000001', 'aaaaaaaa-0002-0000-0000-000000000002');
  EXCEPTION WHEN raise_exception THEN NULL; -- expected RLS denial
  END;
  IF (SELECT owner_id FROM workspace.workspaces WHERE id='aaaaaaaa-1000-0000-0000-000000000001') <> 'aaaaaaaa-0001-0000-0000-000000000001' THEN
    RAISE EXCEPTION 'FAIL: admin-plane ownership transfer completed';
  END IF;
  RAISE NOTICE 'PASS: admin-plane cannot complete ownership transfer';
END $$;
ROLLBACK;
RESET ROLE;
RESET app.is_platform_admin;
RESET app.user_id;

-- 4) Password hash protection: only the dedicated authentication interface.
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SET ROLE site_studio_readonly;
DO $$
BEGIN
  BEGIN
    PERFORM password_hash FROM workspace.users WHERE id='aaaaaaaa-0001-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: readonly can read password_hash';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  IF (SELECT count(*) FROM workspace.users WHERE id='aaaaaaaa-0002-0000-0000-000000000002') <> 1 THEN
    RAISE EXCEPTION 'FAIL: readonly directory read broken';
  END IF;
  RAISE NOTICE 'PASS: readonly cannot read password_hash';
END $$;
RESET ROLE;
SET ROLE site_studio_worker;
DO $$
BEGIN
  BEGIN
    PERFORM password_hash FROM workspace.users WHERE id='aaaaaaaa-0001-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: worker can read password_hash';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    PERFORM 1 FROM workspace.users LIMIT 1;
    RAISE EXCEPTION 'FAIL: worker can read users';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RAISE NOTICE 'PASS: worker has no users access';
END $$;
RESET ROLE;
SET ROLE site_studio_runtime;
SET app.is_platform_admin = 'true'; -- auth/admin-plane lookup by email
DO $$
BEGIN
  BEGIN
    PERFORM password_hash FROM workspace.users WHERE id='aaaaaaaa-0001-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: runtime can read password_hash';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RAISE NOTICE 'PASS: runtime cannot read password_hash, even with admin identity';
END $$;
RESET ROLE;
SET ROLE site_studio_auth;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app.auth_lookup('owner_a@example.test') WHERE password_hash IS NOT NULL) THEN
    RAISE EXCEPTION 'FAIL: dedicated authentication lookup unavailable';
  END IF;
  RAISE NOTICE 'PASS: dedicated authentication lookup works';
END $$;
RESET ROLE;
RESET app.is_platform_admin;
RESET app.user_id;

-- 5) Worker job isolation: status updates only on live jobs, no other tables
-- or columns, authorized job data readable.
SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SELECT app.assign_worker_job('build', 'aaaaaaaa-5000-0000-0000-000000000001', 'site_studio_worker');
SELECT app.assign_worker_job('run', 'aaaaaaaa-4000-0000-0000-000000000001', 'site_studio_worker');
RESET ROLE;
RESET app.user_id;
SET SESSION AUTHORIZATION site_studio_worker;
SET app.job_kind = 'build';
SET app.job_id = 'aaaaaaaa-5000-0000-0000-000000000001';
DO $$
BEGIN
  UPDATE build.builds SET status='running', started_at=now()
    WHERE id='aaaaaaaa-5000-0000-0000-000000000001' AND status='pending';
  IF NOT FOUND THEN RAISE EXCEPTION 'FAIL: worker cannot start pending job'; END IF;
  BEGIN
    PERFORM set_config('app.job_kind', 'run', false);
    PERFORM set_config('app.job_id', 'aaaaaaaa-4000-0000-0000-000000000001', false);
    UPDATE orchestration.agent_runs SET status='running', started_at=now()
      WHERE id='aaaaaaaa-4000-0000-0000-000000000001' AND status='pending';
    IF NOT FOUND THEN RAISE EXCEPTION 'FAIL: worker cannot start pending run'; END IF;
  EXCEPTION WHEN insufficient_privilege THEN
    RAISE EXCEPTION 'FAIL: worker denied agent_runs status update';
  END;
  PERFORM set_config('app.job_kind', 'build', false);
  PERFORM set_config('app.job_id', 'aaaaaaaa-5000-0000-0000-000000000001', false);
  BEGIN
    UPDATE build.builds SET status='pending' WHERE id='aaaaaaaa-5000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: worker resurrected a live job';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    UPDATE build.builds SET preview_url='evil' WHERE id='aaaaaaaa-5000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: worker updated non-job column';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    INSERT INTO build.builds (project_id,status) VALUES ('aaaaaaaa-2000-0000-0000-000000000001','pending');
    RAISE EXCEPTION 'FAIL: worker inserted a build';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    PERFORM 1 FROM privacy.consent_records LIMIT 1;
    RAISE EXCEPTION 'FAIL: worker read privacy table';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  IF (SELECT count(*) FROM workspace.project_files WHERE id='aaaaaaaa-3000-0000-0000-000000000001') <> 1 THEN
    RAISE EXCEPTION 'FAIL: worker cannot read authorized job content';
  END IF;
  RAISE NOTICE 'PASS: worker job isolation';
END $$;
RESET SESSION AUTHORIZATION;
RESET app.job_kind;
RESET app.job_id;

-- 6) Missing / malformed / inactive identities fail closed.
SET ROLE site_studio_runtime;
RESET app.user_id;
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: missing identity read project';
  END IF;
END $$;
SET app.user_id = 'not-a-uuid';
DO $$
BEGIN
  BEGIN
    PERFORM app.current_user_id();
    RAISE EXCEPTION 'FAIL: malformed identity accepted';
  EXCEPTION WHEN invalid_text_representation THEN NULL; END;
END $$;
SET app.user_id = 'aaaaaaaa-0004-0000-0000-000000000004';
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: inactive identity read project';
  END IF;
END $$;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001') <> 1 THEN
    RAISE EXCEPTION 'FAIL: active member read broken';
  END IF;
END $$;
RESET ROLE;
RESET app.user_id;

-- 7) Transaction-local identity: SET LOCAL must not leak after COMMIT.
SET ROLE site_studio_runtime;
BEGIN;
SET LOCAL app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001') <> 1 THEN
    RAISE EXCEPTION 'FAIL: SET LOCAL identity not applied in transaction';
  END IF;
END $$;
COMMIT;
DO $$
BEGIN
  IF (SELECT count(*) FROM workspace.projects WHERE id='aaaaaaaa-2000-0000-0000-000000000001') <> 0 THEN
    RAISE EXCEPTION 'FAIL: identity leaked across transactions';
  END IF;
END $$;
RESET ROLE;

SELECT 'PHASE 3 RBAC TESTS PASSED' AS result;
