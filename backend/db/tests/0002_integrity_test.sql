-- 0002_integrity_test.sql
-- Reproducible integrity tests for 0002. Run after 0001_baseline.sql + 0002_integrity.sql.
-- Fails (ERROR / non-zero via ON_ERROR_STOP) on unexpected success.

\set ON_ERROR_STOP on

DO $$
DECLARE
  v_user_owner uuid := gen_random_uuid();
  v_user_admin uuid := gen_random_uuid();
  v_user_member uuid := gen_random_uuid();
  v_user_outsider uuid := gen_random_uuid();
  v_ws uuid := gen_random_uuid();
  v_ws2 uuid := gen_random_uuid();
  v_project uuid := gen_random_uuid();
  v_project2 uuid := gen_random_uuid();
  v_run uuid := gen_random_uuid();
  v_run2 uuid := gen_random_uuid();
  v_req uuid := gen_random_uuid();
  v_tmp uuid;
  v_before timestamptz;
  v_after timestamptz;
BEGIN
  RAISE NOTICE '== setup ==';
  INSERT INTO workspace.users (id,email,full_name) VALUES
    (v_user_owner,'owner@example.test','Owner'),
    (v_user_admin,'admin@example.test','Admin'),
    (v_user_member,'member@example.test','Member'),
    (v_user_outsider,'outsider@example.test','Outsider');

  -- Valid workspace creation (atomic: workspace + owner member in one tx)
  INSERT INTO workspace.workspaces (id,name,owner_id) VALUES (v_ws,'WS1',v_user_owner);
  INSERT INTO workspace.workspace_members (id,workspace_id,user_id,role)
    VALUES (gen_random_uuid(),v_ws,v_user_owner,'owner');
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  RAISE NOTICE 'PASS: valid workspace creation';

  -- Invalid owner membership (owner_id has no owner member row) -> reject
  BEGIN
    INSERT INTO workspace.workspaces (id,name,owner_id) VALUES (v_ws2,'WS2',v_user_admin);
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: invalid owner membership accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: invalid owner membership accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: invalid owner membership rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- Duplicate/second owner-role member rejected (partial unique index)
  INSERT INTO workspace.workspace_members (id,workspace_id,user_id,role)
    VALUES (gen_random_uuid(),v_ws,v_user_admin,'admin');
  BEGIN
    INSERT INTO workspace.workspace_members (id,workspace_id,user_id,role)
    VALUES (gen_random_uuid(),v_ws,v_user_outsider,'owner'); -- second owner row
    RAISE EXCEPTION 'TEST FAILED: second owner member accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: second owner member accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: second owner member rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- Valid ownership transfer
  INSERT INTO workspace.workspace_members (id,workspace_id,user_id,role)
    VALUES (gen_random_uuid(),v_ws,v_user_member,'member');
  PERFORM workspace.transfer_workspace_ownership(v_ws, v_user_admin);
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  SELECT owner_id INTO v_tmp FROM workspace.workspaces WHERE id=v_ws;
  IF v_tmp <> v_user_admin THEN RAISE EXCEPTION 'TEST FAILED: ownership transfer did not update workspace.owner_id'; END IF;
  IF NOT EXISTS (SELECT 1 FROM workspace.workspace_members WHERE workspace_id=v_ws AND user_id=v_user_admin AND role='owner') THEN
    RAISE EXCEPTION 'TEST FAILED: new owner member role not owner';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM workspace.workspace_members WHERE workspace_id=v_ws AND user_id=v_user_owner AND role='admin') THEN
    RAISE EXCEPTION 'TEST FAILED: old owner not demoted';
  END IF;
  RAISE NOTICE 'PASS: valid ownership transfer';

  -- cannot remove current owner without valid transfer
  BEGIN
    DELETE FROM workspace.workspace_members WHERE workspace_id=v_ws AND user_id=v_user_admin AND role='owner';
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: owner removal accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: owner removal accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: owner removal rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- Valid project creation by member
  INSERT INTO workspace.projects (id,workspace_id,created_by,name) VALUES (v_project,v_ws,v_user_member,'P1');
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  RAISE NOTICE 'PASS: valid project creation';

  -- Project creation by non-member rejected
  BEGIN
    INSERT INTO workspace.projects (id,workspace_id,created_by,name) VALUES (gen_random_uuid(),v_ws,v_user_outsider,'Bad');
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: non-member project creation accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: non-member project creation accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: non-member project creation rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- Agent run by non-member rejected
  BEGIN
    INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt) VALUES (gen_random_uuid(),v_project,v_user_outsider,'hi');
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: non-member agent run accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: non-member agent run accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: non-member agent run rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- valid agent run by member
  INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status)
    VALUES (v_run,v_project,v_user_member,'hello','running');
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  RAISE NOTICE 'PASS: valid agent run creation';

  -- valid build with same-project run
  INSERT INTO build.builds (id,project_id,run_id,status) VALUES (gen_random_uuid(),v_project,v_run,'pending');
  RAISE NOTICE 'PASS: valid build with same-project run';

  -- Cross-project build/run mismatch rejected
  INSERT INTO workspace.projects (id,workspace_id,created_by,name) VALUES (v_project2,v_ws,v_user_admin,'P2');
  INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status)
    VALUES (v_run2,v_project2,v_user_admin,'hello2','running');
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  BEGIN
    INSERT INTO build.builds (id,project_id,run_id,status) VALUES (gen_random_uuid(),v_project,v_run2,'pending');
    RAISE EXCEPTION 'TEST FAILED: cross-project build/run mismatch accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: cross-project build/run mismatch accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: cross-project build/run mismatch rejected (%)', SQLERRM;
  END;

  -- Privacy request/deletion job user mismatch rejected
  INSERT INTO privacy.privacy_requests (id,user_id,request_type,description,status)
    VALUES (v_req,v_user_member,'access','test','submitted');
  BEGIN
    INSERT INTO privacy.deletion_jobs (id,request_id,user_id,job_type)
    VALUES (gen_random_uuid(),v_req,v_user_outsider,'account_data');
    RAISE EXCEPTION 'TEST FAILED: deletion job user mismatch accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: deletion job user mismatch accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: deletion job user mismatch rejected (%)', SQLERRM;
  END;

  -- valid deletion job
  INSERT INTO privacy.deletion_jobs (id,request_id,user_id,job_type)
    VALUES (gen_random_uuid(),v_req,v_user_member,'account_data');
  RAISE NOTICE 'PASS: valid deletion job creation';

  -- Historical records preserved after membership removal
  DELETE FROM workspace.workspace_members WHERE workspace_id=v_ws AND user_id=v_user_member AND role='member';
  SET CONSTRAINTS ALL IMMEDIATE;
  SET CONSTRAINTS ALL DEFERRED;
  IF NOT EXISTS (SELECT 1 FROM workspace.projects WHERE id=v_project) THEN
    RAISE EXCEPTION 'TEST FAILED: project lost after member removal';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM orchestration.agent_runs WHERE id=v_run) THEN
    RAISE EXCEPTION 'TEST FAILED: agent run lost after member removal';
  END IF;
  RAISE NOTICE 'PASS: historical records preserved after membership removal';

  -- Invalid execution timestamps rejected (agent_runs)
  BEGIN
    INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status,started_at,completed_at)
    VALUES (gen_random_uuid(),v_project,v_user_admin,'t','completed', now(), now() - interval '1 minute');
    RAISE EXCEPTION 'TEST FAILED: invalid agent_run timestamps accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM = 'TEST FAILED: invalid agent_run timestamps accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: invalid agent_run timestamps rejected (%)', SQLERRM;
  END;

  -- updated_at behavior verified
  SELECT updated_at INTO v_before FROM workspace.projects WHERE id=v_project;
  PERFORM pg_sleep(0.05);
  UPDATE workspace.projects SET description='changed' WHERE id=v_project;
  SELECT updated_at INTO v_after FROM workspace.projects WHERE id=v_project;
  IF v_after <= v_before THEN
    RAISE EXCEPTION 'TEST FAILED: updated_at did not advance (before=%, after=%)', v_before, v_after;
  END IF;
  RAISE NOTICE 'PASS: updated_at auto-advanced';

  RAISE NOTICE '== ALL TESTS PASSED ==';
END $$;
-- targeted regressions (append)
DO $$
DECLARE
  v_u1 uuid := gen_random_uuid();
  v_u2 uuid := gen_random_uuid();
  v_u3 uuid := gen_random_uuid();
  v_ws uuid := gen_random_uuid();
  v_p uuid := gen_random_uuid();
  v_r uuid := gen_random_uuid();
  v_b uuid := gen_random_uuid();
  v_pr uuid := gen_random_uuid();
  v_before int;
  v_after int;
BEGIN
  RAISE NOTICE '== targeted regressions ==';
  INSERT INTO workspace.users (id,email,full_name) VALUES
    (v_u1,'tr1@example.test','T1'),(v_u2,'tr2@example.test','T2'),(v_u3,'tr3@example.test','T3');
  INSERT INTO workspace.workspaces (id,name,owner_id) VALUES (v_ws,'WSR',v_u1);
  INSERT INTO workspace.workspace_members (id,workspace_id,user_id,role) VALUES
    (gen_random_uuid(),v_ws,v_u1,'owner'),(gen_random_uuid(),v_ws,v_u2,'member');
  SET CONSTRAINTS ALL IMMEDIATE; SET CONSTRAINTS ALL DEFERRED;
  INSERT INTO workspace.projects (id,workspace_id,created_by,name) VALUES (v_p,v_ws,v_u2,'PR');
  INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status) VALUES (v_r,v_p,v_u2,'x','running');
  INSERT INTO build.builds (id,project_id,run_id,status) VALUES (v_b,v_p,v_r,'pending');
  SET CONSTRAINTS ALL IMMEDIATE; SET CONSTRAINTS ALL DEFERRED;

  -- 1) deleting agent run nullifies only builds.run_id; project_id preserved
  DELETE FROM orchestration.agent_runs WHERE id=v_r;
  IF NOT EXISTS (SELECT 1 FROM build.builds WHERE id=v_b AND project_id=v_p AND run_id IS NULL) THEN
    RAISE EXCEPTION 'TEST FAILED: agent run delete did not preserve build/project_id or nullify only run_id';
  END IF;
  RAISE NOTICE 'PASS: agent run delete preserves build + project_id, nullifies run_id only';

  -- 4) cannot bypass by updating project creator to non-member
  BEGIN
    UPDATE workspace.projects SET created_by=v_u3 WHERE id=v_p;
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: project creator update bypass accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM='TEST FAILED: project creator update bypass accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: project creator update bypass rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- 4) cannot bypass by updating project workspace_id to orphan creator membership context
  BEGIN
    -- create other workspace owned by u3
    INSERT INTO workspace.workspaces (id,name,owner_id) VALUES (gen_random_uuid(),'WSX',v_u3);
    INSERT INTO workspace.workspace_members (workspace_id,user_id,role)
      SELECT w.id, v_u3, 'owner' FROM workspace.workspaces w WHERE w.name='WSX';
    SET CONSTRAINTS ALL IMMEDIATE; SET CONSTRAINTS ALL DEFERRED;
    UPDATE workspace.projects SET workspace_id=(SELECT id FROM workspace.workspaces WHERE name='WSX') WHERE id=v_p;
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: project workspace_id update bypass accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM='TEST FAILED: project workspace_id update bypass accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: project workspace_id update bypass rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- 4) cannot bypass by updating agent_run user/project to non-member/mismatch
  INSERT INTO orchestration.agent_runs (id,project_id,user_id,prompt,status) VALUES (gen_random_uuid(),v_p,v_u2,'x2','running');
  BEGIN
    UPDATE orchestration.agent_runs SET user_id=v_u3 WHERE project_id=v_p AND prompt='x2';
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE EXCEPTION 'TEST FAILED: agent_run user update bypass accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM='TEST FAILED: agent_run user update bypass accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: agent_run user update bypass rejected (%)', SQLERRM;
  END;
  SET CONSTRAINTS ALL DEFERRED;

  -- 3) deletion_jobs RESTRICT blocks deleting its parent privacy request
  INSERT INTO privacy.privacy_requests (id,user_id,request_type,description,status) VALUES (v_pr,v_u2,'access','t','submitted');
  INSERT INTO privacy.deletion_jobs (id,request_id,user_id,job_type) VALUES (gen_random_uuid(),v_pr,v_u2,'account_data');
  BEGIN
    DELETE FROM privacy.privacy_requests WHERE id=v_pr;
    RAISE EXCEPTION 'TEST FAILED: privacy request delete with deletion_jobs accepted';
  EXCEPTION WHEN others THEN
    IF SQLERRM='TEST FAILED: privacy request delete with deletion_jobs accepted' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: privacy request delete restricted while deletion_jobs exist (%)', SQLERRM;
  END;

  -- 3) deleting user with deletion_jobs is RESTRICTED (original semantics)
  INSERT INTO privacy.privacy_requests (id,user_id,request_type,description,status) VALUES (gen_random_uuid(),v_u2,'access','t2','submitted');
  INSERT INTO privacy.deletion_jobs (id,request_id,user_id,job_type)
    SELECT gen_random_uuid(), pr.id, v_u2, 'account_data' FROM privacy.privacy_requests pr WHERE pr.user_id=v_u2 AND pr.description='t2';
  BEGIN
    DELETE FROM workspace.users WHERE id=v_u2;
    RAISE EXCEPTION 'TEST FAILED: user delete with deletion_jobs accepted (RESTRICT weakened)';
  EXCEPTION WHEN others THEN
    IF SQLERRM='TEST FAILED: user delete with deletion_jobs accepted (RESTRICT weakened)' THEN RAISE; END IF;
    RAISE NOTICE 'PASS: user delete restricted when deletion_jobs exist (%)', SQLERRM;
  END;

  RAISE NOTICE '== TARGETED REGRESSIONS PASSED ==';
END $$;
