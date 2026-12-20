-- Focused final-contract regressions; all fixtures and test roles roll back.
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE site_studio_test_worker_other LOGIN INHERIT NOSUPERUSER NOBYPASSRLS
  NOCREATEDB NOCREATEROLE IN ROLE site_studio_worker;
CREATE FUNCTION pg_temp.check_true(p_ok boolean, p_label text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  IF p_ok IS DISTINCT FROM true THEN RAISE EXCEPTION 'FAIL: %', p_label; END IF;
END;
$$;
CREATE FUNCTION pg_temp.denied(p_sql text, p_state text DEFAULT '42501')
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  EXECUTE p_sql;
  RAISE EXCEPTION 'FAIL: unexpected success: %', p_sql;
EXCEPTION WHEN OTHERS THEN
  IF SQLSTATE <> p_state THEN RAISE; END IF;
END;
$$;
SET LOCAL app.is_platform_admin = 'true';
INSERT INTO workspace.users(id,email,password_hash,is_active) VALUES
  ('dddddddd-0000-0000-0000-000000000001','final-a@example.test','fixture-not-a-real-hash',true),
  ('dddddddd-0000-0000-0000-000000000002','final-b@example.test','fixture-not-a-real-hash',true),
  ('dddddddd-0000-0000-0000-000000000003','final-inactive@example.test','fixture-not-a-real-hash',false);
INSERT INTO workspace.workspaces(id,name,owner_id) VALUES
  ('dddddddd-1000-0000-0000-000000000001','Final A','dddddddd-0000-0000-0000-000000000001'),
  ('dddddddd-1000-0000-0000-000000000002','Final B','dddddddd-0000-0000-0000-000000000002');
INSERT INTO workspace.workspace_members(workspace_id,user_id,role)
  SELECT id,owner_id,'owner' FROM workspace.workspaces WHERE name IN ('Final A','Final B');
INSERT INTO workspace.projects(id,workspace_id,created_by,name) VALUES
  ('dddddddd-2000-0000-0000-000000000001','dddddddd-1000-0000-0000-000000000001','dddddddd-0000-0000-0000-000000000001','Final project A'),
  ('dddddddd-2000-0000-0000-000000000002','dddddddd-1000-0000-0000-000000000002','dddddddd-0000-0000-0000-000000000002','Final project B');
INSERT INTO workspace.project_files(id,project_id,file_path,content) VALUES
  ('dddddddd-3000-0000-0000-000000000001','dddddddd-2000-0000-0000-000000000001','a.txt','A content'),
  ('dddddddd-3000-0000-0000-000000000002','dddddddd-2000-0000-0000-000000000002','b.txt','B content');
INSERT INTO workspace.file_revisions(file_id,revision_number,content,created_by) VALUES
  ('dddddddd-3000-0000-0000-000000000001',1,'A revision','dddddddd-0000-0000-0000-000000000001'),
  ('dddddddd-3000-0000-0000-000000000002',1,'B revision','dddddddd-0000-0000-0000-000000000002');
INSERT INTO orchestration.agent_runs(id,project_id,user_id,prompt) VALUES
  ('dddddddd-4000-0000-0000-000000000001','dddddddd-2000-0000-0000-000000000001','dddddddd-0000-0000-0000-000000000001','A run'),
  ('dddddddd-4000-0000-0000-000000000002','dddddddd-2000-0000-0000-000000000001','dddddddd-0000-0000-0000-000000000001','Other run same project'),
  ('dddddddd-4000-0000-0000-000000000003','dddddddd-2000-0000-0000-000000000002','dddddddd-0000-0000-0000-000000000002','B run');
INSERT INTO orchestration.run_events(run_id,event_type) SELECT id,'fixture' FROM orchestration.agent_runs
  WHERE id::text LIKE 'dddddddd-%';
INSERT INTO build.builds(id,project_id,run_id) VALUES
  ('dddddddd-5000-0000-0000-000000000001','dddddddd-2000-0000-0000-000000000001','dddddddd-4000-0000-0000-000000000001'),
  ('dddddddd-5000-0000-0000-000000000002','dddddddd-2000-0000-0000-000000000001','dddddddd-4000-0000-0000-000000000002'),
  ('dddddddd-5000-0000-0000-000000000003','dddddddd-2000-0000-0000-000000000002','dddddddd-4000-0000-0000-000000000003');
INSERT INTO build.build_diagnostics(build_id,severity,source,message) SELECT id,'info','fixture','diagnostic'
  FROM build.builds WHERE id::text LIKE 'dddddddd-%';
SET CONSTRAINTS ALL IMMEDIATE;
SET CONSTRAINTS ALL DEFERRED;

SET SESSION AUTHORIZATION site_studio_runtime;
SET LOCAL app.user_id = 'dddddddd-0000-0000-0000-000000000001';
SELECT pg_temp.denied('SELECT password_hash FROM workspace.users');
SELECT pg_temp.denied('SELECT to_jsonb(u) FROM workspace.users u');
SELECT pg_temp.denied($q$UPDATE workspace.users SET password_hash='forged'$q$);
SELECT pg_temp.denied($q$INSERT INTO workspace.users(email,password_hash) VALUES ('forged@example.test','forged')$q$);
SELECT pg_temp.denied($q$SELECT * FROM app.auth_lookup('final-a@example.test')$q$);
SELECT pg_temp.denied($q$SELECT app.auth_set_password('dddddddd-0000-0000-0000-000000000001','forged')$q$);
SELECT pg_temp.denied('SET ROLE site_studio_auth');
SELECT pg_temp.denied($q$SELECT app.assign_worker_job('run','dddddddd-4000-0000-0000-000000000003','site_studio_worker')$q$);
SELECT pg_temp.denied($q$SELECT app.assign_worker_job('run','dddddddd-4000-0000-0000-000000000001','site_studio_auth')$q$, '22023');
SELECT pg_temp.denied($q$UPDATE orchestration.agent_runs SET worker_login='site_studio_worker'$q$);
SELECT pg_temp.denied($q$INSERT INTO orchestration.agent_runs(project_id,user_id,prompt,worker_login)
  VALUES ('dddddddd-2000-0000-0000-000000000001','dddddddd-0000-0000-0000-000000000001','forged','site_studio_worker')$q$);
SELECT app.assign_worker_job('run','dddddddd-4000-0000-0000-000000000001','site_studio_worker');
SELECT app.assign_worker_job('build','dddddddd-5000-0000-0000-000000000001','site_studio_worker');
SELECT app.assign_worker_job('run','dddddddd-4000-0000-0000-000000000002','site_studio_test_worker_other');
SELECT app.assign_worker_job('build','dddddddd-5000-0000-0000-000000000002','site_studio_test_worker_other');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION site_studio_auth;
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM app.auth_lookup('final-a@example.test')), 'exact auth lookup');
SELECT pg_temp.check_true(NOT EXISTS(SELECT 1 FROM app.auth_lookup('final-inactive@example.test')), 'inactive auth blocked');
SELECT pg_temp.check_true(NOT EXISTS(SELECT 1 FROM app.auth_lookup('missing@example.test')), 'missing auth blocked');
SELECT pg_temp.check_true(NOT EXISTS(SELECT 1 FROM app.auth_lookup(NULL)), 'null auth blocked');
SELECT pg_temp.denied('SELECT email FROM workspace.users');
SELECT pg_temp.denied('SELECT * FROM workspace.projects');
SELECT pg_temp.denied('SET ROLE site_studio_runtime');
SELECT pg_temp.denied($q$SELECT app.auth_set_password('dddddddd-0000-0000-0000-000000000001','')$q$, '22023');
SELECT app.auth_set_password('dddddddd-0000-0000-0000-000000000001','replacement-fixture-not-a-real-hash');
SELECT pg_temp.check_true((SELECT password_hash = 'replacement-fixture-not-a-real-hash'
  FROM app.auth_lookup('final-a@example.test')), 'auth password write');
RESET SESSION AUTHORIZATION;

SET SESSION AUTHORIZATION site_studio_worker;
SET LOCAL app.job_kind = 'run';
SET LOCAL app.job_id = '';
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM workspace.projects), 'missing job denied');
SET LOCAL app.job_id = 'not-a-uuid';
SELECT pg_temp.denied('SELECT * FROM workspace.projects','22P02');
SET LOCAL app.job_kind = 'run';
SET LOCAL app.job_id = 'dddddddd-4000-0000-0000-000000000001';
-- Forged member/admin settings must not activate permissive member policies.
SET LOCAL app.user_id = 'dddddddd-0000-0000-0000-000000000002';
SET LOCAL app.is_platform_admin = 'true';
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM workspace.projects), 'worker sees assigned project only');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM workspace.project_files), 'worker files scoped');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM workspace.file_revisions), 'worker revisions scoped');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM orchestration.agent_runs), 'same-project other run denied');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM orchestration.run_events), 'run events scoped');
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM build.builds), 'run does not authorize builds');
SELECT pg_temp.denied($q$UPDATE orchestration.agent_runs SET worker_login='site_studio_worker'$q$);
SELECT pg_temp.denied($q$SELECT app.assign_worker_job('run','dddddddd-4000-0000-0000-000000000003','site_studio_worker')$q$);
SELECT pg_temp.denied('SET ROLE site_studio_auth');
SET LOCAL app.job_id = 'dddddddd-4000-0000-0000-000000000002';
SET LOCAL app.user_id = 'dddddddd-0000-0000-0000-000000000001';
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM orchestration.agent_runs), 'cannot steal same-project assignment');
WITH changed AS (UPDATE orchestration.agent_runs SET status='running' RETURNING id)
  SELECT pg_temp.check_true((SELECT count(*) = 0 FROM changed), 'cannot update unassigned job');
SET LOCAL app.job_id = 'dddddddd-4000-0000-0000-000000000003';
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM workspace.projects), 'cross-workspace job denied');
SET LOCAL app.job_kind = 'build';
SET LOCAL app.job_id = 'dddddddd-5000-0000-0000-000000000001';
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM build.builds), 'exact build authorized');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM build.build_diagnostics), 'exact diagnostics authorized');
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM orchestration.agent_runs), 'linked run readable for build');
WITH changed AS (UPDATE orchestration.agent_runs SET status='completed' RETURNING id)
  SELECT pg_temp.check_true((SELECT count(*) = 0 FROM changed), 'build cannot update linked run');
UPDATE build.builds SET status='running' WHERE id='dddddddd-5000-0000-0000-000000000001';
SELECT pg_temp.denied($q$UPDATE build.builds SET status='pending'$q$, '42501');
UPDATE build.builds SET status='succeeded' WHERE id='dddddddd-5000-0000-0000-000000000001';
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM workspace.project_files), 'terminal job loses content access');
WITH changed AS (UPDATE build.builds SET status='running' RETURNING id)
  SELECT pg_temp.check_true((SELECT count(*) = 0 FROM changed), 'terminal job cannot reopen');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION site_studio_test_worker_other;
-- INHERIT works without SET ROLE; assignment is tied to session_user, not a GUC.
SET LOCAL app.job_kind = 'run';
SET LOCAL app.job_id = 'dddddddd-4000-0000-0000-000000000002';
SELECT pg_temp.check_true((SELECT count(*) = 1 FROM orchestration.agent_runs), 'independent worker login authorized');
SET LOCAL app.job_id = 'dddddddd-4000-0000-0000-000000000001';
SELECT pg_temp.check_true((SELECT count(*) = 0 FROM workspace.project_files), 'independent login cannot steal job');
RESET SESSION AUTHORIZATION;
SET CONSTRAINTS ALL IMMEDIATE;
ROLLBACK;
SELECT 'PHASE 5 SECURITY TESTS PASSED' AS result;
