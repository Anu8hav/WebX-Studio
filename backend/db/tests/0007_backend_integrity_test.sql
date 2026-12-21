-- 0007_backend_integrity_test.sql
-- B03.1 constraints, grants, provenance and erasure under disposable PG16.
\set ON_ERROR_STOP on

BEGIN;
DELETE FROM privacy.privacy_audit_logs
  WHERE request_id = 'eeeeeeee-7000-0000-0000-000000000001'
     OR deletion_job_id = 'eeeeeeee-6000-0000-0000-000000000001';
DELETE FROM privacy.deletion_jobs WHERE request_id = 'eeeeeeee-7000-0000-0000-000000000001';
DELETE FROM privacy.privacy_requests WHERE id = 'eeeeeeee-7000-0000-0000-000000000001';
DELETE FROM build.builds WHERE id = 'eeeeeeee-5000-0000-0000-000000000001';
DELETE FROM orchestration.project_messages
  WHERE id = 'eeeeeeee-9000-0000-0000-000000000001'
     OR user_id = 'eeeeeeee-0001-0000-0000-000000000001';
DELETE FROM orchestration.project_plans
  WHERE id = 'eeeeeeee-a000-0000-0000-000000000001'
     OR approved_by = 'eeeeeeee-0001-0000-0000-000000000001';
DELETE FROM workspace.project_snapshots
  WHERE id IN ('eeeeeeee-8000-0000-0000-000000000001', 'eeeeeeee-8000-0000-0000-000000000002')
     OR created_by = 'eeeeeeee-0001-0000-0000-000000000001';
DELETE FROM workspace.workspace_members WHERE user_id = 'eeeeeeee-0001-0000-0000-000000000001';
DELETE FROM workspace.users WHERE id = 'eeeeeeee-0001-0000-0000-000000000001';
COMMIT;

SET app.user_id = 'eeeeeeee-0001-0000-0000-000000000001';
SET app.is_platform_admin = 'false';
BEGIN;
INSERT INTO workspace.users (id,email,full_name,password_hash,is_active)
  VALUES ('eeeeeeee-0001-0000-0000-000000000001','b03-erasure@example.test','B03 Erasure','hash-e',true);
INSERT INTO workspace.workspace_members (workspace_id,user_id,role)
  VALUES ('aaaaaaaa-1000-0000-0000-000000000001','eeeeeeee-0001-0000-0000-000000000001','member');
INSERT INTO orchestration.project_messages (id,project_id,user_id,role,content)
  VALUES ('eeeeeeee-9000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001',
          'eeeeeeee-0001-0000-0000-000000000001','user','erase this conversation detail');
INSERT INTO orchestration.project_plans (id,project_id,revision,plan,approved_by)
  VALUES ('eeeeeeee-a000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001',99,
          '{"erase":true}'::jsonb,'eeeeeeee-0001-0000-0000-000000000001');
INSERT INTO workspace.project_snapshots (id,project_id,label,source_revision,manifest,created_by)
  VALUES ('eeeeeeee-8000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001','b03-1-a',1,
          jsonb_build_array(jsonb_build_object('path','a.txt','revision',1,'sha256',repeat('0',64))),
          'eeeeeeee-0001-0000-0000-000000000001'),
         ('eeeeeeee-8000-0000-0000-000000000002','aaaaaaaa-2000-0000-0000-000000000001','b03-1-b',1,
          jsonb_build_array(jsonb_build_object('path','b.txt','revision',1,'sha256',repeat('1',64))),
          'eeeeeeee-0001-0000-0000-000000000001');
INSERT INTO build.builds (id,project_id,status)
  VALUES ('eeeeeeee-5000-0000-0000-000000000001','aaaaaaaa-2000-0000-0000-000000000001','pending');
UPDATE build.builds SET source_snapshot_id = 'eeeeeeee-8000-0000-0000-000000000001'
  WHERE id = 'eeeeeeee-5000-0000-0000-000000000001';
INSERT INTO privacy.privacy_requests (id,user_id,request_type,description,status,assigned_to)
  VALUES ('eeeeeeee-7000-0000-0000-000000000001','eeeeeeee-0001-0000-0000-000000000001',
          'erasure','B03.1 sensitive detail','in_progress','aaaaaaaa-0003-0000-0000-000000000003');
INSERT INTO privacy.deletion_jobs (id,request_id,user_id,job_type)
  VALUES ('eeeeeeee-6000-0000-0000-000000000001','eeeeeeee-7000-0000-0000-000000000001',
          'eeeeeeee-0001-0000-0000-000000000001','account_data');
COMMIT;
RESET app.user_id;
RESET app.is_platform_admin;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
      WHERE conrelid = 'orchestration.project_messages'::regclass AND contype = 'p')
     OR NOT EXISTS (SELECT 1 FROM pg_constraint
      WHERE conrelid = 'orchestration.project_plans'::regclass AND contype = 'p')
     OR NOT EXISTS (SELECT 1 FROM pg_constraint
      WHERE conrelid = 'workspace.project_snapshots'::regclass AND contype = 'p') THEN
    RAISE EXCEPTION 'FAIL: B03 tables lack primary keys';
  END IF;

  BEGIN
    INSERT INTO workspace.project_snapshots (project_id,label,source_revision,manifest,created_by)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001','bad-missing-hash',1,
              '[{"path":"a.txt","revision":1}]'::jsonb,
              'aaaaaaaa-0002-0000-0000-000000000002');
    RAISE EXCEPTION 'FAIL: malformed manifest accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO workspace.project_snapshots (project_id,label,source_revision,manifest,created_by)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001','bad-conflicting-path',1,
              '[{"path":"a","revision":1,"sha256":"0000000000000000000000000000000000000000000000000000000000000000"},
                {"path":"A/b","revision":1,"sha256":"1111111111111111111111111111111111111111111111111111111111111111"}]'::jsonb,
              'aaaaaaaa-0002-0000-0000-000000000002');
    RAISE EXCEPTION 'FAIL: conflicting manifest paths accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;

  IF NOT has_table_privilege('site_studio_runtime','orchestration.project_messages','SELECT')
     OR NOT has_table_privilege('site_studio_runtime','orchestration.project_messages','INSERT')
     OR has_table_privilege('site_studio_runtime','orchestration.project_messages','UPDATE')
     OR has_table_privilege('site_studio_runtime','orchestration.project_messages','DELETE')
     OR NOT has_table_privilege('site_studio_runtime','orchestration.project_plans','SELECT')
     OR has_table_privilege('site_studio_runtime','orchestration.project_plans','UPDATE')
     OR NOT has_table_privilege('site_studio_runtime','workspace.project_snapshots','SELECT')
     OR has_table_privilege('site_studio_runtime','workspace.project_snapshots','DELETE')
     OR NOT has_table_privilege('site_studio_readonly','workspace.project_snapshots','SELECT')
     OR has_table_privilege('site_studio_readonly','workspace.project_snapshots','INSERT')
     OR has_table_privilege('site_studio_worker','workspace.project_snapshots','SELECT') THEN
    RAISE EXCEPTION 'FAIL: B03 least-privilege grants';
  END IF;
  RAISE NOTICE 'PASS: B03.1 keys, manifest validation and grants';
END $$;

SET ROLE site_studio_runtime;
SET app.user_id = 'bbbbbbbb-2000-0000-0000-000000000002';
SET app.is_platform_admin = 'false';
DO $$
BEGIN
  BEGIN
    INSERT INTO orchestration.project_messages (project_id,user_id,role,content)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001','aaaaaaaa-0002-0000-0000-000000000002',
              'user','impersonated');
    RAISE EXCEPTION 'FAIL: actor impersonation accepted';
  EXCEPTION WHEN check_violation OR insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
RESET app.user_id;
RESET app.is_platform_admin;

SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SET app.is_platform_admin = 'false';
DO $$
BEGIN
  BEGIN
    UPDATE build.builds SET source_snapshot_id = 'eeeeeeee-8000-0000-0000-000000000002'
      WHERE id = 'eeeeeeee-5000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: provenance rewrite accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    UPDATE build.builds SET source_snapshot_id = NULL
      WHERE id = 'eeeeeeee-5000-0000-0000-000000000001';
    RAISE EXCEPTION 'FAIL: provenance clearing accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'PASS: B03.1 actor isolation and immutable build provenance';
END $$;
RESET ROLE;
RESET app.user_id;
RESET app.is_platform_admin;

SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0003-0000-0000-000000000003';
SET app.is_platform_admin = 'true';
SELECT privacy.erase_account('eeeeeeee-6000-0000-0000-000000000001', 'b03-1-sql-review');
RESET ROLE;
RESET app.user_id;
RESET app.is_platform_admin;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM orchestration.project_messages
      WHERE user_id = 'eeeeeeee-0001-0000-0000-000000000001')
     OR EXISTS (SELECT 1 FROM orchestration.project_plans
      WHERE approved_by = 'eeeeeeee-0001-0000-0000-000000000001')
     OR EXISTS (SELECT 1 FROM workspace.project_snapshots
      WHERE created_by = 'eeeeeeee-0001-0000-0000-000000000001') THEN
    RAISE EXCEPTION 'FAIL: B03 content survived erasure';
  END IF;
  IF (SELECT source_snapshot_id FROM build.builds
      WHERE id = 'eeeeeeee-5000-0000-0000-000000000001') IS NOT NULL THEN
    RAISE EXCEPTION 'FAIL: erased provenance was not cleared by FK';
  END IF;
  IF (SELECT erased_at FROM workspace.users
      WHERE id = 'eeeeeeee-0001-0000-0000-000000000001') IS NULL THEN
    RAISE EXCEPTION 'FAIL: subject not erased';
  END IF;
  RAISE NOTICE 'PASS: B03.1 erasure removes conversation, plans and snapshots';
END $$;
