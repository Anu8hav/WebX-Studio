-- Apply 0001-0005. Bootstrap only as migration owner; assertions use restricted roles.
-- Everything rolls back, so this test can run repeatedly without cleanup privileges.
\set ON_ERROR_STOP on
BEGIN;
CREATE FUNCTION pg_temp.denied(p_sql text, p_state text DEFAULT '42501')
RETURNS void LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
  EXECUTE p_sql;
  RAISE EXCEPTION 'FAIL: unexpected success: %', p_sql;
EXCEPTION WHEN OTHERS THEN
  IF SQLSTATE <> p_state THEN RAISE; END IF;
END;
$$;
CREATE FUNCTION pg_temp.assert_true(p_value boolean, p_label text)
RETURNS void LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
  IF p_value IS DISTINCT FROM true THEN RAISE EXCEPTION 'FAIL: %', p_label; END IF;
END;
$$;

SET LOCAL app.is_platform_admin = 'true';
INSERT INTO workspace.users(id, email, full_name, password_hash, is_active) VALUES
  ('cccccccc-0000-0000-0000-000000000001', 'privacy-a@example.test', 'Subject A', 'secret-a', true),
  ('cccccccc-0000-0000-0000-000000000002', 'privacy-b@example.test', 'Subject B', 'secret-b', true),
  ('cccccccc-0000-0000-0000-000000000003', 'privacy-admin@example.test', 'Compliance', 'secret-c', true),
  ('cccccccc-0000-0000-0000-000000000004', 'privacy-inactive@example.test', 'Inactive', NULL, false);
INSERT INTO workspace.workspaces(id, name, owner_id) VALUES
  ('cccccccc-1000-0000-0000-000000000001', 'Privacy workspace', 'cccccccc-0000-0000-0000-000000000002'),
  ('cccccccc-1000-0000-0000-000000000002', 'Owned blocker', 'cccccccc-0000-0000-0000-000000000001');
INSERT INTO workspace.workspace_members(workspace_id, user_id, role) VALUES
  ('cccccccc-1000-0000-0000-000000000001', 'cccccccc-0000-0000-0000-000000000002', 'owner'),
  ('cccccccc-1000-0000-0000-000000000001', 'cccccccc-0000-0000-0000-000000000001', 'member'),
  ('cccccccc-1000-0000-0000-000000000002', 'cccccccc-0000-0000-0000-000000000001', 'owner');
INSERT INTO workspace.projects(id, workspace_id, created_by, name) VALUES
  ('cccccccc-2000-0000-0000-000000000001', 'cccccccc-1000-0000-0000-000000000001',
   'cccccccc-0000-0000-0000-000000000002', 'Collaborator project'),
  ('cccccccc-2000-0000-0000-000000000002', 'cccccccc-1000-0000-0000-000000000001',
   'cccccccc-0000-0000-0000-000000000001', 'Subject-created project');
INSERT INTO workspace.project_files(id, project_id, file_path, content) VALUES
  ('cccccccc-3000-0000-0000-000000000001', 'cccccccc-2000-0000-0000-000000000001', 'shared.txt', 'collaborator data');
INSERT INTO workspace.file_revisions(id, file_id, revision_number, content, created_by) VALUES
  ('cccccccc-3100-0000-0000-000000000001', 'cccccccc-3000-0000-0000-000000000001', 1,
   'subject contribution', 'cccccccc-0000-0000-0000-000000000001');
INSERT INTO orchestration.agent_runs(id, project_id, user_id, prompt, status) VALUES
  ('cccccccc-4000-0000-0000-000000000001', 'cccccccc-2000-0000-0000-000000000001',
   'cccccccc-0000-0000-0000-000000000001', 'subject personal prompt', 'running');
INSERT INTO orchestration.run_events(run_id, event_type, event_data) VALUES
  ('cccccccc-4000-0000-0000-000000000001', 'output', '{"personal":"subject output"}');
INSERT INTO build.builds(id, project_id, run_id, status) VALUES
  ('cccccccc-5000-0000-0000-000000000001', 'cccccccc-2000-0000-0000-000000000001',
   'cccccccc-4000-0000-0000-000000000001', 'running');
INSERT INTO build.build_diagnostics(build_id, severity, source, message) VALUES
  ('cccccccc-5000-0000-0000-000000000001', 'info', 'test', 'personal diagnostic');
SET CONSTRAINTS ALL IMMEDIATE;
SET CONSTRAINTS ALL DEFERRED;

SET LOCAL ROLE site_studio_runtime;
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SELECT pg_temp.assert_true(NOT rolsuper AND NOT rolbypassrls, 'restricted runtime')
  FROM pg_roles WHERE rolname = current_user;
INSERT INTO privacy.processor_registry(id, processor_name, service_type, processing_purpose, is_active) VALUES
  ('cccccccc-6000-0000-0000-000000000001', 'Phase4 processor', 'storage', 'store user data', true),
  ('cccccccc-6000-0000-0000-000000000002', 'Phase4 retired processor', 'AI', 'historical processing', false);
SET LOCAL app.is_platform_admin = 'false';
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';

-- Consent versions remain historical; withdrawal is immediate and regrant is new evidence.
SELECT privacy.record_consent('analytics', 'notice-v1', 'account', true);
SELECT privacy.record_consent('analytics', 'notice-v2', 'account', true);
SELECT pg_temp.assert_true((SELECT count(*) = 2 FROM privacy.consent_records), 'consent history');
SELECT pg_temp.assert_true((SELECT count(*) = 1 FROM privacy.consent_records WHERE status = 'withdrawn'), 'old grant withdrawn');
SELECT privacy.record_consent('analytics', 'notice-v2', 'account', false);
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM privacy.consent_records WHERE status = 'granted'), 'withdrawal effective');
SELECT pg_temp.denied($q$SELECT privacy.record_consent('', 'v1', 'account', true)$q$, '22023');
SELECT pg_temp.denied($q$UPDATE privacy.consent_records SET consent_version = 'forged'$q$);
SELECT pg_temp.denied($q$DELETE FROM privacy.consent_records$q$);
SELECT pg_temp.denied($q$INSERT INTO privacy.consent_records(user_id,purpose,consent_version,status,consented_at,source)
  VALUES ('cccccccc-0000-0000-0000-000000000002','x','v1','granted',now(),'forged')$q$);

SELECT privacy.submit_request('access', 'personal access detail') AS access_id \gset
SELECT privacy.submit_request('correction', 'personal correction detail') AS correction_id \gset
SELECT privacy.submit_request('erasure', 'personal erasure detail') AS erasure_id \gset
SELECT privacy.submit_request('erasure', 'second request cannot bypass holds') AS second_erasure_id \gset
SELECT privacy.submit_request('withdraw_consent') AS withdrawal_id \gset
SELECT privacy.submit_request('grievance') AS grievance_id \gset
SELECT pg_temp.assert_true((SELECT due_at >= submitted_at FROM privacy.privacy_requests WHERE id = :'access_id'), 'deadline tracked');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L)', :'access_id', 'under_review'));
SELECT pg_temp.denied(format('SELECT privacy.plan_erasure(%L)', :'erasure_id'));
SELECT pg_temp.denied(format('SELECT privacy.export_personal_data(%L)', :'access_id'));
SELECT pg_temp.denied($q$UPDATE privacy.privacy_requests SET status='resolved', resolved_at=now()$q$);
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.privacy_audit_logs), 'ordinary user cannot read audit');
SELECT pg_temp.denied($q$INSERT INTO privacy.privacy_audit_logs(action, resource_type) VALUES ('forged', 'test')$q$);

SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000002';
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.privacy_requests), 'cross-user request read blocked');
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.consent_records), 'cross-user consent read blocked');
SELECT pg_temp.denied(format('SELECT privacy.export_personal_data(%L)', :'access_id'));
SELECT pg_temp.denied(format('SELECT privacy.correct_profile(%L, %L, %L)', :'correction_id', 'stolen@example.test', 'Stolen'));
SELECT pg_temp.denied($q$INSERT INTO privacy.processor_registry(processor_name,service_type,processing_purpose)
  VALUES ('unauthorized', 'AI', 'test')$q$);

SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'access_id', 'resolved', 'skip'), '23514');
SELECT privacy.transition_request(:'access_id', 'under_review');
SELECT privacy.transition_request(:'access_id', 'in_progress');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'access_id', 'resolved', 'not exported'), '23514');
-- Admin-plane privilege does not authorize another user's content export.
SELECT pg_temp.denied(format('SELECT privacy.export_personal_data(%L)', :'access_id'));
SELECT privacy.transition_request(:'correction_id', 'under_review');
SELECT privacy.transition_request(:'correction_id', 'in_progress');
SELECT privacy.transition_request(:'erasure_id', 'under_review');
SELECT privacy.transition_request(:'erasure_id', 'in_progress');
SELECT privacy.transition_request(:'withdrawal_id', 'under_review');
SELECT privacy.transition_request(:'withdrawal_id', 'in_progress');
SELECT privacy.transition_request(:'grievance_id', 'under_review');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L)', :'grievance_id', 'rejected'), '22023');
SELECT privacy.transition_request(:'grievance_id', 'rejected', 'unsupported request; no personal details');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L)', :'grievance_id', 'under_review'), '23514');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000002';
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'access_id', 'resolved', 'wrong assignee'));
SET LOCAL app.is_platform_admin = 'false';
SELECT pg_temp.denied(format('SELECT privacy.export_personal_data(%L)', :'access_id'));
SELECT pg_temp.denied(format('SELECT privacy.correct_profile(%L, %L, %L)', :'correction_id', 'stolen@example.test', 'Stolen'));
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';
SELECT privacy.export_personal_data(:'access_id') AS export_payload \gset
SELECT pg_temp.assert_true(NOT (:'export_payload'::jsonb->'profile' ? 'password_hash'), 'no password export');
SELECT pg_temp.assert_true(:'export_payload'::jsonb->'profile'->>'email' = 'privacy-a@example.test', 'own profile');
SELECT pg_temp.assert_true(jsonb_array_length(:'export_payload'::jsonb->'runs') = 1, 'own execution exported');
SELECT pg_temp.assert_true(jsonb_array_length(:'export_payload'::jsonb->'run_events') = 1, 'own events exported');
SELECT pg_temp.assert_true(jsonb_array_length(:'export_payload'::jsonb->'diagnostics') = 1, 'own diagnostics exported');
SELECT pg_temp.assert_true(jsonb_array_length(:'export_payload'::jsonb->'projects') = 1 AND
  :'export_payload'::jsonb->'projects'->0->>'name' = 'Subject-created project', 'other creator not exported');
SELECT pg_temp.assert_true(position('secret-' in :'export_payload') = 0, 'no credentials anywhere in export');
SELECT pg_temp.denied(format('SELECT privacy.correct_profile(%L, %L, %L)', :'correction_id', 'bad', 'Name'), '22023');
SELECT privacy.correct_profile(:'correction_id', 'privacy-corrected@example.test', 'Corrected Name');
SELECT pg_temp.assert_true((SELECT full_name = 'Corrected Name' FROM workspace.users
  WHERE id = 'cccccccc-0000-0000-0000-000000000001'), 'correction persisted');
SELECT privacy.record_consent('marketing', 'v1', 'account', true);

SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT privacy.transition_request(:'access_id', 'resolved', 'export returned to subject');
SELECT privacy.transition_request(:'correction_id', 'resolved', 'profile corrected');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'withdrawal_id', 'resolved', 'not withdrawn'), '23514');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';
SET LOCAL app.is_platform_admin = 'false';
SELECT privacy.record_consent('marketing', 'v1', 'account', false);
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT privacy.transition_request(:'withdrawal_id', 'resolved', 'all grants withdrawn');
SELECT privacy.plan_erasure(:'erasure_id');
SELECT privacy.plan_erasure(:'erasure_id');
SELECT pg_temp.assert_true((SELECT count(*) = 3 FROM privacy.deletion_jobs WHERE request_id = :'erasure_id'), 'idempotent plan includes inactive processor');
SELECT privacy.transition_request(:'second_erasure_id', 'under_review');
SELECT privacy.transition_request(:'second_erasure_id', 'in_progress');
SELECT privacy.plan_erasure(:'second_erasure_id');
SELECT id AS second_account_job FROM privacy.deletion_jobs WHERE request_id = :'second_erasure_id' AND job_type = 'account_data' \gset
SELECT id AS second_external_job FROM privacy.deletion_jobs WHERE request_id = :'second_erasure_id'
  AND processor_id = 'cccccccc-6000-0000-0000-000000000001' \gset
SELECT id AS account_job FROM privacy.deletion_jobs WHERE request_id = :'erasure_id' AND job_type = 'account_data' \gset
SELECT id AS external_job FROM privacy.deletion_jobs WHERE request_id = :'erasure_id'
  AND processor_id = 'cccccccc-6000-0000-0000-000000000001' \gset
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'erasure_id', 'resolved', 'premature'), '23514');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'erasure_id', 'rejected', 'hide jobs'), '23514');
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', ''), '22023');
SELECT privacy.set_retention(:'account_job', now() + interval '1 day', 'legal-hold-case-42');
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
SELECT pg_temp.denied(format('SELECT privacy.set_retention(%L, now(), %L)', :'account_job', ''), '23514');
SELECT privacy.set_retention(:'account_job', now() - interval '1 second', 'legal-hold-expired-case-42');
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
SELECT pg_temp.assert_true((SELECT status = 'pending' FROM privacy.deletion_jobs WHERE id = :'account_job'), 'blocked erasure atomic');
SELECT pg_temp.denied($q$UPDATE privacy.deletion_jobs SET status='completed'$q$);
SELECT pg_temp.denied($q$DELETE FROM privacy.deletion_jobs$q$);
SELECT pg_temp.denied($q$UPDATE privacy.privacy_audit_logs SET action='forged'$q$);
SELECT pg_temp.denied($q$DELETE FROM privacy.privacy_audit_logs$q$);
SELECT pg_temp.denied($q$TRUNCATE privacy.privacy_audit_logs$q$);
SELECT pg_temp.assert_true(EXISTS (SELECT 1 FROM privacy.privacy_audit_logs WHERE action = 'export'), 'export audited');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM privacy.privacy_audit_logs
  WHERE details::text LIKE '%personal%' OR details::text LIKE '%Corrected Name%'), 'audit minimizes personal payload');

-- Runtime owner removes only the owned workspace. Shared contributions still block.
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';
SET LOCAL app.is_platform_admin = 'false';
DELETE FROM workspace.workspaces WHERE id = 'cccccccc-1000-0000-0000-000000000002';
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
-- Approved shared-revision redaction requires an operator: runtime revisions are immutable.
RESET ROLE;
UPDATE workspace.file_revisions SET content = '[redacted]', created_by = NULL
  WHERE id = 'cccccccc-3100-0000-0000-000000000001';
SET LOCAL ROLE site_studio_runtime;
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';
SET LOCAL app.is_platform_admin = 'false';
DELETE FROM workspace.projects WHERE id = 'cccccccc-2000-0000-0000-000000000002';
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
WITH changed AS (
  UPDATE orchestration.agent_runs SET status = 'completed'
    WHERE id = 'cccccccc-4000-0000-0000-000000000001' RETURNING id
) SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM changed), 'admin cannot mutate private execution');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000002';
SET LOCAL app.is_platform_admin = 'false';
SELECT app.assign_worker_job('run', 'cccccccc-4000-0000-0000-000000000001', 'site_studio_worker');
SELECT app.assign_worker_job('build', 'cccccccc-5000-0000-0000-000000000001', 'site_studio_worker');
RESET ROLE;
SET SESSION AUTHORIZATION site_studio_worker;
SET LOCAL app.job_kind = 'run';
SET LOCAL app.job_id = 'cccccccc-4000-0000-0000-000000000001';
UPDATE orchestration.agent_runs SET status = 'completed'
  WHERE id = 'cccccccc-4000-0000-0000-000000000001';
SET LOCAL app.job_kind = 'build';
SET LOCAL app.job_id = 'cccccccc-5000-0000-0000-000000000001';
UPDATE build.builds SET status = 'succeeded'
  WHERE id = 'cccccccc-5000-0000-0000-000000000001';
RESET SESSION AUTHORIZATION;
SET LOCAL ROLE site_studio_runtime;
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL app.is_platform_admin = 'true';
SELECT privacy.set_retention(:'second_account_job', now() + interval '1 day', 'cross-request-account-hold');
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'review-42'), '23514');
SELECT privacy.set_retention(:'second_account_job', NULL, NULL);
SELECT privacy.erase_account(:'account_job', 'review-42-shared-and-unattributed-content-remediated');
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'repeat'), '23514');
SELECT pg_temp.assert_true((SELECT status = 'completed' AND attempt_count = 1
  FROM privacy.deletion_jobs WHERE id = :'account_job'), 'internal erasure completed');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'erasure_id', 'resolved', 'no external confirmation'), '23514');

SELECT pg_temp.denied(format('SELECT privacy.advance_processor_deletion(%L, %L, %L)', :'external_job', 'completed', 'skip'), '23514');
SELECT privacy.set_retention(:'external_job', now() + interval '1 day', 'processor-legal-hold');
SELECT pg_temp.denied(format('SELECT privacy.advance_processor_deletion(%L, %L)', :'external_job', 'running'), '23514');
SELECT privacy.set_retention(:'external_job', NULL, NULL);
SELECT privacy.set_retention(:'second_external_job', now() + interval '1 day', 'cross-request-processor-hold');
SELECT pg_temp.denied(format('SELECT privacy.advance_processor_deletion(%L, %L)', :'external_job', 'running'), '23514');
SELECT privacy.set_retention(:'second_external_job', NULL, NULL);
SELECT privacy.advance_processor_deletion(:'external_job', 'running');
SELECT pg_temp.denied(format('SELECT privacy.advance_processor_deletion(%L, %L)', :'external_job', 'completed'), '22023');
SELECT privacy.advance_processor_deletion(:'external_job', 'failed', 'processor-timeout-ticket');
SELECT privacy.advance_processor_deletion(:'external_job', 'running');
SELECT privacy.advance_processor_deletion(:'external_job', 'completed', 'processor-confirmation-receipt-42');
SELECT pg_temp.assert_true((SELECT attempt_count = 2 AND confirmed_at IS NOT NULL
  FROM privacy.deletion_jobs WHERE id = :'external_job'), 'confirmed retry tracked');
SELECT pg_temp.denied(format('SELECT privacy.advance_processor_deletion(%L, %L)', :'external_job', 'running'), '23514');
SELECT id AS retired_job FROM privacy.deletion_jobs WHERE request_id = :'erasure_id'
  AND processor_id = 'cccccccc-6000-0000-0000-000000000002' \gset
SELECT privacy.advance_processor_deletion(:'retired_job', 'running');
SELECT privacy.advance_processor_deletion(:'retired_job', 'completed', 'retired-processor-confirmation-43');
INSERT INTO privacy.processor_registry(id, processor_name, service_type, processing_purpose) VALUES
  ('cccccccc-6000-0000-0000-000000000003', 'Phase4 late processor', 'storage', 'late inventory discovery');
SELECT pg_temp.denied(format('SELECT privacy.transition_request(%L, %L, %L)', :'erasure_id', 'resolved', 'late processor missing'), '23514');
SELECT privacy.plan_erasure(:'erasure_id');
SELECT id AS late_job FROM privacy.deletion_jobs WHERE request_id = :'erasure_id'
  AND processor_id = 'cccccccc-6000-0000-0000-000000000003' \gset
SELECT privacy.advance_processor_deletion(:'late_job', 'running');
SELECT privacy.advance_processor_deletion(:'late_job', 'completed', 'late-processor-confirmation-44');
SELECT privacy.transition_request(:'erasure_id', 'resolved', 'internal purge and processor confirmations recorded');

-- Actual restricted reads confirm purge, collaborator survival and fail-closed identity.
SELECT pg_temp.assert_true((SELECT email LIKE '%@erased.invalid' AND full_name IS NULL
  AND NOT is_active FROM workspace.users
  WHERE id = 'cccccccc-0000-0000-0000-000000000001'), 'profile scrubbed, not merely disabled');
RESET ROLE;
-- The auth role can confirm erased credentials are unavailable without exposing hashes to runtime.
SET LOCAL ROLE site_studio_auth;
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM app.auth_lookup(
  'cccccccc-0000-0000-0000-000000000001@erased.invalid')), 'erased credentials unavailable');
RESET ROLE;
SELECT pg_temp.assert_true((SELECT password_hash IS NULL FROM workspace.users
  WHERE id = 'cccccccc-0000-0000-0000-000000000001'), 'physical credential purge');
SET LOCAL ROLE site_studio_runtime;
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM privacy.consent_records
  WHERE user_id = 'cccccccc-0000-0000-0000-000000000001'), 'consent payload deleted');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM privacy.privacy_requests
  WHERE user_id = 'cccccccc-0000-0000-0000-000000000001' AND description IS NOT NULL), 'request payload scrubbed');
SELECT pg_temp.denied($q$UPDATE workspace.users SET is_active=true
  WHERE id='cccccccc-0000-0000-0000-000000000001'$q$, '23514');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000002';
SET LOCAL app.is_platform_admin = 'false';
SELECT pg_temp.assert_true(EXISTS (SELECT 1 FROM workspace.project_files
  WHERE content = 'collaborator data'), 'collaborator files preserved');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM orchestration.agent_runs
  WHERE id = 'cccccccc-4000-0000-0000-000000000001'), 'run physically deleted');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM orchestration.run_events
  WHERE run_id = 'cccccccc-4000-0000-0000-000000000001'), 'events physically deleted');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM build.builds
  WHERE id = 'cccccccc-5000-0000-0000-000000000001'), 'build physically deleted');
SELECT pg_temp.assert_true(NOT EXISTS (SELECT 1 FROM build.build_diagnostics
  WHERE build_id = 'cccccccc-5000-0000-0000-000000000001'), 'diagnostics physically deleted');
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.deletion_jobs), 'cross-user job evidence blocked');

SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000001';
SET LOCAL app.is_platform_admin = 'true';
SELECT pg_temp.denied($q$SELECT privacy.submit_request('access')$q$);
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.privacy_requests), 'erased admin flag fails closed');
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.privacy_audit_logs), 'erased audit access blocked');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000004';
SELECT pg_temp.denied($q$SELECT privacy.submit_request('access')$q$);
SELECT pg_temp.assert_true((SELECT count(*) = 0 FROM privacy.processor_registry), 'inactive admin fails closed');
SET LOCAL app.user_id = '';
SELECT pg_temp.denied($q$SELECT privacy.submit_request('access')$q$);
SET LOCAL app.user_id = 'not-a-uuid';
SELECT pg_temp.denied($q$SELECT privacy.submit_request('access')$q$, '22P02');
SET LOCAL app.user_id = 'cccccccc-0000-0000-0000-000000000003';
SET LOCAL ROLE site_studio_readonly;
SELECT pg_temp.denied($q$SELECT privacy.submit_request('access')$q$);
SELECT pg_temp.denied(format('SELECT privacy.export_personal_data(%L)', :'access_id'));
SET LOCAL ROLE site_studio_worker;
SELECT pg_temp.denied($q$SELECT 1 FROM privacy.privacy_requests$q$);
SELECT pg_temp.denied(format('SELECT privacy.erase_account(%L, %L)', :'account_job', 'worker'));
SELECT pg_temp.denied($q$SELECT privacy.require_identity(true)$q$);
RESET ROLE;
SET CONSTRAINTS ALL IMMEDIATE;
ROLLBACK;
SELECT 'PHASE 4 PRIVACY TESTS PASSED' AS result;
