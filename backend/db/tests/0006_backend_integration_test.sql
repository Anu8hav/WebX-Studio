-- 0006_backend_integration_test.sql
-- B03 backend tables, permissions and RLS under the restricted runtime role.
\set ON_ERROR_STOP on

BEGIN;
DELETE FROM orchestration.project_messages WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM orchestration.project_plans WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
UPDATE build.builds SET source_snapshot_id = NULL WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
DELETE FROM workspace.project_snapshots WHERE project_id IN ('aaaaaaaa-2000-0000-0000-000000000001', 'bbbbbbbb-2000-0000-0000-000000000001');
COMMIT;

-- Authorized runtime writes: conversation, approved plan, snapshot and build
-- provenance all use the authenticated identity and transaction-local GUCs.
SET ROLE site_studio_runtime;
SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
SET app.is_platform_admin = 'false';
BEGIN;
INSERT INTO orchestration.project_messages (project_id, user_id, role, content)
  VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'aaaaaaaa-0002-0000-0000-000000000002', 'user', 'Continue the café project')
       , ('aaaaaaaa-2000-0000-0000-000000000001', 'aaaaaaaa-0002-0000-0000-000000000002', 'assistant', 'Plan approved');
INSERT INTO orchestration.project_plans (project_id, revision, plan, approved_by)
  VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 1,
          '{"tasks":["restore","continue"]}'::jsonb,
          'aaaaaaaa-0002-0000-0000-000000000002');
INSERT INTO workspace.project_snapshots (project_id, label, source_revision, manifest, created_by)
  VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'b03-sql', 1,
          '[{"path":"a.txt","revision":1,"sha256":"0000000000000000000000000000000000000000000000000000000000000000"}]'::jsonb,
          'aaaaaaaa-0002-0000-0000-000000000002');
UPDATE build.builds b
  SET source_snapshot_id = s.id
  FROM workspace.project_snapshots s
  WHERE b.id = 'aaaaaaaa-5000-0000-0000-000000000001'
    AND s.project_id = b.project_id AND s.label = 'b03-sql';
COMMIT;

DO $$
BEGIN
  IF (SELECT count(*) FROM orchestration.project_messages
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001') <> 2 THEN
    RAISE EXCEPTION 'FAIL: B03 conversation not persisted';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM orchestration.project_plans
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001' AND revision = 1) THEN
    RAISE EXCEPTION 'FAIL: B03 approved plan not persisted';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM build.builds b
      JOIN workspace.project_snapshots s ON s.id = b.source_snapshot_id
      WHERE b.id = 'aaaaaaaa-5000-0000-0000-000000000001' AND s.label = 'b03-sql') THEN
    RAISE EXCEPTION 'FAIL: build-to-source mapping missing';
  END IF;
  IF NOT has_table_privilege(current_user, 'orchestration.project_messages', 'INSERT')
     OR NOT has_table_privilege(current_user, 'orchestration.project_plans', 'INSERT')
     OR NOT has_table_privilege(current_user, 'workspace.project_snapshots', 'INSERT')
     OR NOT has_column_privilege(current_user, 'build.builds', 'source_snapshot_id', 'UPDATE') THEN
    RAISE EXCEPTION 'FAIL: runtime B03 permissions missing';
  END IF;
  RAISE NOTICE 'PASS: B03 runtime writes, build mapping and permissions';
END $$;
RESET app.is_platform_admin;
RESET app.user_id;
RESET ROLE;

-- Cross-workspace denial for member B against project A.
SET ROLE site_studio_runtime;
SET app.user_id = 'bbbbbbbb-2000-0000-0000-000000000002';
SET app.is_platform_admin = 'false';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM orchestration.project_messages
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001')
     OR EXISTS (SELECT 1 FROM orchestration.project_plans
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001')
     OR EXISTS (SELECT 1 FROM workspace.project_snapshots
      WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001') THEN
    RAISE EXCEPTION 'FAIL: cross-workspace B03 read';
  END IF;
  BEGIN
    INSERT INTO orchestration.project_messages (project_id, user_id, role, content)
      VALUES ('aaaaaaaa-2000-0000-0000-000000000001',
              'bbbbbbbb-2000-0000-0000-000000000002', 'user', 'cross-workspace');
    RAISE EXCEPTION 'FAIL: cross-workspace B03 write';
  EXCEPTION WHEN check_violation OR insufficient_privilege THEN
    NULL;
  END;
  UPDATE build.builds SET status = 'running'
    WHERE id = 'aaaaaaaa-5000-0000-0000-000000000001';
  IF FOUND THEN RAISE EXCEPTION 'FAIL: cross-workspace build update'; END IF;
  RAISE NOTICE 'PASS: B03 cross-workspace read and write denial';
END $$;
RESET app.is_platform_admin;
RESET app.user_id;
RESET ROLE;
