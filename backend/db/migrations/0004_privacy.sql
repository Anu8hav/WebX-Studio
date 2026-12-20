-- Phase 4: database controls supporting privacy operations, not legal certification.
-- Apply as the migration owner after 0003. Existing inconsistent data fails closed.
BEGIN;

ALTER TABLE workspace.users ADD COLUMN erased_at timestamptz;
ALTER TABLE privacy.privacy_requests
  ADD COLUMN due_at timestamptz NOT NULL DEFAULT (now() + interval '30 days'),
  ADD COLUMN fulfilled_at timestamptz,
  ADD CONSTRAINT privacy_due_after_submission CHECK (due_at >= submitted_at),
  ADD CONSTRAINT privacy_fulfilled_after_submission
    CHECK (fulfilled_at IS NULL OR fulfilled_at >= submitted_at);
ALTER TABLE privacy.deletion_jobs
  ADD COLUMN processor_id uuid REFERENCES privacy.processor_registry(id) ON DELETE RESTRICT,
  ADD COLUMN retain_until timestamptz,
  ADD COLUMN retention_reason text,
  ADD COLUMN review_reference text,
  ADD COLUMN confirmation_reference text,
  ADD COLUMN confirmed_at timestamptz,
  ADD CONSTRAINT privacy_retention_evidence CHECK (
    (retain_until IS NULL AND retention_reason IS NULL) OR
    (retain_until IS NOT NULL AND NULLIF(btrim(retention_reason), '') IS NOT NULL)),
  ADD CONSTRAINT privacy_processor_job CHECK (
    processor_id IS NULL OR job_type = 'external_processor_data'),
  ADD CONSTRAINT privacy_external_confirmation CHECK (
    job_type <> 'external_processor_data' OR status <> 'completed' OR
    (processor_id IS NOT NULL AND confirmed_at IS NOT NULL AND
     NULLIF(btrim(confirmation_reference), '') IS NOT NULL)),
  ADD CONSTRAINT privacy_confirmation_pair CHECK (
    (confirmed_at IS NULL AND confirmation_reference IS NULL) OR
    (confirmed_at IS NOT NULL AND NULLIF(btrim(confirmation_reference), '') IS NOT NULL)),
  ADD CONSTRAINT privacy_job_completion CHECK (
    status <> 'completed' OR (started_at IS NOT NULL AND completed_at IS NOT NULL));

CREATE UNIQUE INDEX privacy_one_current_consent
  ON privacy.consent_records(user_id, purpose) WHERE status = 'granted';
CREATE UNIQUE INDEX privacy_one_processor_job
  ON privacy.deletion_jobs(request_id, processor_id) WHERE processor_id IS NOT NULL;
CREATE INDEX privacy_retention_queue ON privacy.deletion_jobs(retain_until)
  WHERE status IN ('pending', 'failed');

CREATE OR REPLACE FUNCTION app.is_active_user(p_user_id uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT p_user_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM workspace.users
    WHERE id = p_user_id AND is_active AND erased_at IS NULL);
$$;

-- The FK-required account stub cannot be reactivated through existing account APIs.
CREATE FUNCTION privacy.prevent_reactivation()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF OLD.erased_at IS NOT NULL THEN
    RAISE EXCEPTION 'erased account is immutable' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$$;
CREATE TRIGGER privacy_erased_account_immutable BEFORE UPDATE ON workspace.users
  FOR EACH ROW EXECUTE FUNCTION privacy.prevent_reactivation();

-- All mutation entry points are runtime-only; workers and readonly cannot call them.
-- SECURITY DEFINER bypasses RLS only after explicit active-identity/subject checks.
CREATE FUNCTION privacy.require_identity(p_admin boolean DEFAULT false)
RETURNS uuid LANGUAGE plpgsql SET search_path = '' AS $$
DECLARE v_actor uuid := app.current_user_id();
BEGIN
  IF NOT app.is_active_user(v_actor) OR
     (p_admin AND NOT app.is_platform_admin()) THEN
    RAISE EXCEPTION 'privacy authorization required' USING ERRCODE = '42501';
  END IF;
  RETURN v_actor;
END;
$$;

-- Replace permissive Phase 3 privacy policies. No direct lifecycle/history writes.
REVOKE ALL ON ALL TABLES IN SCHEMA privacy
  FROM site_studio_runtime, site_studio_readonly, site_studio_worker;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA privacy
  FROM site_studio_runtime, site_studio_readonly, site_studio_worker;
GRANT SELECT ON ALL TABLES IN SCHEMA privacy TO site_studio_runtime, site_studio_readonly;
GRANT INSERT, UPDATE ON privacy.processor_registry TO site_studio_runtime;

DROP POLICY consent_self_all ON privacy.consent_records;
DROP POLICY privacy_requests_self_read ON privacy.privacy_requests;
DROP POLICY privacy_requests_self_insert ON privacy.privacy_requests;
DROP POLICY privacy_requests_admin_update ON privacy.privacy_requests;
DROP POLICY deletion_jobs_self_read ON privacy.deletion_jobs;
DROP POLICY deletion_jobs_admin_all ON privacy.deletion_jobs;
DROP POLICY privacy_audit_self_read ON privacy.privacy_audit_logs;
DROP POLICY privacy_audit_insert ON privacy.privacy_audit_logs;
DROP POLICY processor_registry_read ON privacy.processor_registry;
DROP POLICY processor_registry_admin_all ON privacy.processor_registry;

CREATE POLICY consent_read ON privacy.consent_records FOR SELECT USING (
  app.is_active_user(app.current_user_id()) AND
  (user_id = app.current_user_id() OR app.is_platform_admin()));
CREATE POLICY request_read ON privacy.privacy_requests FOR SELECT USING (
  app.is_active_user(app.current_user_id()) AND
  (user_id = app.current_user_id() OR app.is_platform_admin()));
-- Job evidence and compliance audit details are admin-plane only.
CREATE POLICY deletion_job_read ON privacy.deletion_jobs FOR SELECT USING (
  app.is_active_user(app.current_user_id()) AND app.is_platform_admin());
CREATE POLICY audit_compliance_read ON privacy.privacy_audit_logs FOR SELECT USING (
  app.is_active_user(app.current_user_id()) AND app.is_platform_admin());
CREATE POLICY processor_read ON privacy.processor_registry FOR SELECT USING (
  app.is_active_user(app.current_user_id()));
CREATE POLICY processor_insert ON privacy.processor_registry FOR INSERT WITH CHECK (
  app.is_active_user(app.current_user_id()) AND app.is_platform_admin());
CREATE POLICY processor_update ON privacy.processor_registry FOR UPDATE USING (
  app.is_active_user(app.current_user_id()) AND app.is_platform_admin())
  WITH CHECK (app.is_active_user(app.current_user_id()) AND app.is_platform_admin());

-- Store identifiers and state only, never profiles, prompts, corrections or exports.
CREATE FUNCTION privacy.audit_change()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_row jsonb := CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
BEGIN
  INSERT INTO privacy.privacy_audit_logs
    (actor_id, action, resource_type, resource_id, request_id, deletion_job_id, details)
  VALUES (app.current_user_id(), lower(TG_OP), TG_TABLE_NAME, v_row->>'id',
    CASE WHEN TG_TABLE_NAME = 'privacy_requests' THEN (v_row->>'id')::uuid
         WHEN TG_TABLE_NAME = 'deletion_jobs' THEN (v_row->>'request_id')::uuid END,
    CASE WHEN TG_TABLE_NAME = 'deletion_jobs' THEN (v_row->>'id')::uuid END,
    jsonb_strip_nulls(jsonb_build_object('status', v_row->>'status',
      'retain_until', v_row->>'retain_until',
      'retention_reason', v_row->>'retention_reason',
      'confirmation_reference', v_row->>'confirmation_reference')));
  RETURN COALESCE(NEW, OLD);
END;
$$;
CREATE TRIGGER privacy_consent_audit AFTER INSERT OR UPDATE OR DELETE ON privacy.consent_records
  FOR EACH ROW EXECUTE FUNCTION privacy.audit_change();
CREATE TRIGGER privacy_request_audit AFTER INSERT OR UPDATE ON privacy.privacy_requests
  FOR EACH ROW EXECUTE FUNCTION privacy.audit_change();
CREATE TRIGGER privacy_job_audit AFTER INSERT OR UPDATE ON privacy.deletion_jobs
  FOR EACH ROW EXECUTE FUNCTION privacy.audit_change();
CREATE TRIGGER privacy_processor_audit AFTER INSERT OR UPDATE ON privacy.processor_registry
  FOR EACH ROW EXECUTE FUNCTION privacy.audit_change();

CREATE FUNCTION privacy.record_consent(
  p_purpose text, p_version text, p_source text, p_granted boolean)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(); v_id uuid;
BEGIN
  -- Serializes grants, withdrawals and account erasure for this subject.
  PERFORM 1 FROM workspace.users WHERE id = v_actor AND erased_at IS NULL FOR UPDATE;
  IF NOT FOUND OR NOT app.is_active_user(v_actor) THEN
    RAISE EXCEPTION 'inactive subject' USING ERRCODE = '42501';
  END IF;
  IF p_granted IS NULL OR NULLIF(btrim(p_purpose), '') IS NULL OR
     NULLIF(btrim(p_version), '') IS NULL OR NULLIF(btrim(p_source), '') IS NULL THEN
    RAISE EXCEPTION 'purpose, notice version, source and decision required' USING ERRCODE = '22023';
  END IF;
  UPDATE privacy.consent_records
    SET status = 'withdrawn', withdrawn_at = clock_timestamp()
    WHERE user_id = v_actor AND purpose = p_purpose AND status = 'granted'
    RETURNING id INTO v_id;
  IF p_granted THEN
    INSERT INTO privacy.consent_records(user_id, purpose, consent_version, status, consented_at, source)
      VALUES (v_actor, p_purpose, p_version, 'granted', clock_timestamp(), p_source)
      RETURNING id INTO v_id;
  END IF;
  RETURN v_id;
END;
$$;

CREATE FUNCTION privacy.submit_request(p_type text, p_description text DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(); v_id uuid;
BEGIN
  PERFORM 1 FROM workspace.users WHERE id = v_actor AND erased_at IS NULL FOR UPDATE;
  IF NOT FOUND OR NOT app.is_active_user(v_actor) THEN
    RAISE EXCEPTION 'inactive subject' USING ERRCODE = '42501';
  END IF;
  INSERT INTO privacy.privacy_requests(user_id, request_type, description)
    VALUES (v_actor, p_type, p_description) RETURNING id INTO v_id;
  RETURN v_id;
END;
$$;

CREATE FUNCTION privacy.transition_request(p_request uuid, p_status text, p_note text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(true); v_req privacy.privacy_requests;
BEGIN
  SELECT * INTO v_req FROM privacy.privacy_requests WHERE id = p_request FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'request unavailable' USING ERRCODE = '22023'; END IF;
  IF NOT ((v_req.status = 'submitted' AND p_status = 'under_review') OR
          (v_req.status = 'under_review' AND p_status IN ('in_progress', 'rejected')) OR
          (v_req.status = 'in_progress' AND p_status IN ('resolved', 'rejected'))) THEN
    RAISE EXCEPTION 'invalid request transition' USING ERRCODE = '23514';
  END IF;
  IF v_req.status <> 'submitted' AND v_req.assigned_to IS DISTINCT FROM v_actor THEN
    RAISE EXCEPTION 'assigned compliance actor required' USING ERRCODE = '42501';
  END IF;
  IF p_status IN ('resolved', 'rejected') AND NULLIF(btrim(p_note), '') IS NULL THEN
    RAISE EXCEPTION 'resolution reason required' USING ERRCODE = '22023';
  END IF;
  IF p_status = 'resolved' THEN
    IF v_req.request_type IN ('access', 'correction') AND v_req.fulfilled_at IS NULL THEN
      RAISE EXCEPTION 'request not fulfilled' USING ERRCODE = '23514';
    END IF;
    IF v_req.request_type = 'withdraw_consent' AND EXISTS (
      SELECT 1 FROM privacy.consent_records WHERE user_id = v_req.user_id AND status = 'granted'
    ) THEN RAISE EXCEPTION 'consent still granted' USING ERRCODE = '23514'; END IF;
    IF v_req.request_type = 'erasure' AND (
      NOT EXISTS (SELECT 1 FROM workspace.users WHERE id = v_req.user_id AND erased_at IS NOT NULL) OR
      NOT EXISTS (SELECT 1 FROM privacy.deletion_jobs WHERE request_id = p_request
                  AND job_type = 'account_data' AND status = 'completed') OR
      EXISTS (SELECT 1 FROM privacy.deletion_jobs WHERE request_id = p_request AND status <> 'completed') OR
      EXISTS (SELECT 1 FROM privacy.processor_registry p WHERE NOT EXISTS (
        SELECT 1 FROM privacy.deletion_jobs j WHERE j.request_id = p_request
          AND j.processor_id = p.id AND j.status = 'completed'))
    ) THEN RAISE EXCEPTION 'erasure or processor confirmation incomplete' USING ERRCODE = '23514'; END IF;
  END IF;
  -- Once destructive work starts, rejection cannot hide outstanding deletion.
  IF p_status = 'rejected' AND EXISTS (
    SELECT 1 FROM privacy.deletion_jobs WHERE request_id = p_request
  ) THEN RAISE EXCEPTION 'planned erasure must be completed' USING ERRCODE = '23514'; END IF;
  UPDATE privacy.privacy_requests SET status = p_status, assigned_to = v_actor,
    resolved_at = CASE WHEN p_status IN ('resolved', 'rejected') THEN clock_timestamp() END,
    resolution_notes = p_note WHERE id = p_request;
END;
$$;

-- Self-service export only: compliance status never grants access to another
-- subject's project content. No password hash or other members' profiles.
CREATE FUNCTION privacy.export_personal_data(p_request uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(); v_export jsonb;
BEGIN
  PERFORM 1 FROM privacy.privacy_requests WHERE id = p_request AND user_id = v_actor
    AND request_type = 'access' AND status = 'in_progress' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'authorized access request required' USING ERRCODE = '42501'; END IF;
  SELECT jsonb_build_object(
    'profile', (SELECT to_jsonb(u) - 'password_hash' FROM workspace.users u WHERE id = v_actor),
    'consents', COALESCE((SELECT jsonb_agg(to_jsonb(c)) FROM privacy.consent_records c WHERE user_id = v_actor), '[]'),
    'requests', COALESCE((SELECT jsonb_agg(to_jsonb(r) - 'assigned_to') FROM privacy.privacy_requests r WHERE user_id = v_actor), '[]'),
    'memberships', COALESCE((SELECT jsonb_agg(to_jsonb(m)) FROM workspace.workspace_members m WHERE user_id = v_actor), '[]'),
    'projects', COALESCE((SELECT jsonb_agg(to_jsonb(p)) FROM workspace.projects p
      WHERE created_by = v_actor AND app.is_member(p.workspace_id)), '[]'),
    'runs', COALESCE((SELECT jsonb_agg(to_jsonb(r)) FROM orchestration.agent_runs r
      WHERE user_id = v_actor AND app.is_member(app.workspace_of_project(r.project_id))), '[]'),
    'run_events', COALESCE((SELECT jsonb_agg(to_jsonb(e)) FROM orchestration.run_events e
      JOIN orchestration.agent_runs r ON r.id = e.run_id
      WHERE r.user_id = v_actor AND app.is_member(app.workspace_of_project(r.project_id))), '[]'),
    'builds', COALESCE((SELECT jsonb_agg(to_jsonb(b)) FROM build.builds b
      JOIN orchestration.agent_runs r ON r.id = b.run_id
      WHERE r.user_id = v_actor AND app.is_member(app.workspace_of_project(r.project_id))), '[]'),
    'diagnostics', COALESCE((SELECT jsonb_agg(to_jsonb(d)) FROM build.build_diagnostics d
      JOIN build.builds b ON b.id = d.build_id JOIN orchestration.agent_runs r ON r.id = b.run_id
      WHERE r.user_id = v_actor AND app.is_member(app.workspace_of_project(r.project_id))), '[]'),
    'revisions', COALESCE((SELECT jsonb_agg(to_jsonb(r)) FROM workspace.file_revisions r
      JOIN workspace.project_files f ON f.id = r.file_id
      WHERE r.created_by = v_actor AND app.is_member(app.workspace_of_project(f.project_id))), '[]')
  ) INTO v_export;
  UPDATE privacy.privacy_requests SET fulfilled_at = clock_timestamp() WHERE id = p_request;
  INSERT INTO privacy.privacy_audit_logs(actor_id, action, resource_type, resource_id, request_id)
    VALUES (v_actor, 'export', 'privacy_requests', p_request::text, p_request);
  RETURN v_export;
END;
$$;

CREATE FUNCTION privacy.correct_profile(p_request uuid, p_email text, p_full_name text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity();
BEGIN
  PERFORM 1 FROM privacy.privacy_requests WHERE id = p_request AND user_id = v_actor
    AND request_type = 'correction' AND status = 'in_progress' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'authorized correction request required' USING ERRCODE = '42501'; END IF;
  IF p_email IS NULL OR p_email !~ '^[^[:space:]@]+@[^[:space:]@]+[.][^[:space:]@]+$' OR
     NULLIF(btrim(p_full_name), '') IS NULL THEN
    RAISE EXCEPTION 'valid email and name required' USING ERRCODE = '22023';
  END IF;
  UPDATE workspace.users SET email = p_email, full_name = p_full_name
    WHERE id = v_actor AND is_active AND erased_at IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'inactive subject' USING ERRCODE = '42501'; END IF;
  UPDATE privacy.privacy_requests SET fulfilled_at = clock_timestamp() WHERE id = p_request;
  INSERT INTO privacy.privacy_audit_logs(actor_id, action, resource_type, resource_id, request_id)
    VALUES (v_actor, 'correct_profile', 'users', v_actor::text, p_request);
END;
$$;

CREATE FUNCTION privacy.plan_erasure(p_request uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(true); v_req privacy.privacy_requests;
BEGIN
  SELECT * INTO v_req FROM privacy.privacy_requests WHERE id = p_request FOR UPDATE;
  IF NOT FOUND OR v_req.request_type <> 'erasure' OR v_req.status <> 'in_progress' OR
     v_req.assigned_to IS DISTINCT FROM v_actor THEN
    RAISE EXCEPTION 'assigned erasure request required' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM privacy.deletion_jobs
                 WHERE request_id = p_request AND job_type = 'account_data') THEN
    INSERT INTO privacy.deletion_jobs(request_id, user_id, job_type)
      VALUES (p_request, v_req.user_id, 'account_data');
  END IF;
  -- Inactive processors may still hold data. Registry absence is not confirmation.
  INSERT INTO privacy.deletion_jobs(request_id, user_id, job_type, processor_id)
    SELECT p_request, v_req.user_id, 'external_processor_data', p.id
    FROM privacy.processor_registry p
    WHERE NOT EXISTS (SELECT 1 FROM privacy.deletion_jobs j
                      WHERE j.request_id = p_request AND j.processor_id = p.id);
END;
$$;

CREATE FUNCTION privacy.set_retention(p_job uuid, p_until timestamptz, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(true);
BEGIN
  PERFORM 1 FROM privacy.privacy_requests r JOIN privacy.deletion_jobs j ON j.request_id = r.id
    WHERE j.id = p_job AND r.assigned_to = v_actor AND r.status = 'in_progress' FOR UPDATE OF r;
  IF NOT FOUND THEN RAISE EXCEPTION 'assigned job required' USING ERRCODE = '42501'; END IF;
  -- Holds and destructive operations share the subject lock, even across requests.
  PERFORM 1 FROM workspace.users u JOIN privacy.deletion_jobs j ON j.user_id = u.id
    WHERE j.id = p_job FOR UPDATE OF u;
  -- Expired holds remain as evidence. Only an authorized new decision changes them.
  UPDATE privacy.deletion_jobs j SET retain_until = p_until, retention_reason = p_reason
    FROM privacy.privacy_requests r WHERE j.id = p_job AND r.id = j.request_id
      AND r.assigned_to = v_actor AND r.status = 'in_progress' AND j.status <> 'completed';
  IF NOT FOUND THEN RAISE EXCEPTION 'mutable assigned job required' USING ERRCODE = '42501'; END IF;
END;
$$;

CREATE FUNCTION privacy.advance_processor_deletion(p_job uuid, p_status text, p_reference text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(true); v_job privacy.deletion_jobs;
BEGIN
  -- Lock the request first: resolution, planning and job completion serialize.
  PERFORM 1 FROM privacy.privacy_requests r JOIN privacy.deletion_jobs j ON j.request_id = r.id
    WHERE j.id = p_job AND r.request_type = 'erasure' AND r.status = 'in_progress'
      AND r.assigned_to = v_actor FOR UPDATE OF r;
  IF NOT FOUND THEN RAISE EXCEPTION 'assigned job required' USING ERRCODE = '42501'; END IF;
  SELECT * INTO v_job FROM privacy.deletion_jobs WHERE id = p_job FOR UPDATE;
  PERFORM 1 FROM workspace.users WHERE id = v_job.user_id FOR UPDATE;
  IF v_job.job_type <> 'external_processor_data' OR v_job.processor_id IS NULL OR
     EXISTS (SELECT 1 FROM privacy.deletion_jobs held
       WHERE held.user_id = v_job.user_id AND held.processor_id = v_job.processor_id
         AND held.status <> 'completed' AND held.retain_until > clock_timestamp()) OR
     NOT ((v_job.status IN ('pending', 'failed') AND p_status = 'running') OR
          (v_job.status = 'running' AND p_status IN ('completed', 'failed'))) THEN
    RAISE EXCEPTION 'invalid or retained processor job transition' USING ERRCODE = '23514';
  END IF;
  IF p_status IN ('completed', 'failed') AND NULLIF(btrim(p_reference), '') IS NULL THEN
    RAISE EXCEPTION 'processor confirmation or failure reference required' USING ERRCODE = '22023';
  END IF;
  UPDATE privacy.deletion_jobs SET status = p_status,
    attempt_count = attempt_count + CASE WHEN p_status = 'running' THEN 1 ELSE 0 END,
    started_at = CASE WHEN p_status = 'running' THEN clock_timestamp() ELSE started_at END,
    completed_at = CASE WHEN p_status = 'completed' THEN clock_timestamp() END,
    confirmed_at = CASE WHEN p_status = 'completed' THEN clock_timestamp() END,
    confirmation_reference = CASE WHEN p_status = 'completed' THEN p_reference END,
    error_message = CASE WHEN p_status = 'failed' THEN p_reference END
    WHERE id = p_job;
END;
$$;

CREATE FUNCTION privacy.erase_account(p_job uuid, p_review_reference text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_actor uuid := privacy.require_identity(true); v_job privacy.deletion_jobs;
BEGIN
  PERFORM 1 FROM privacy.privacy_requests r JOIN privacy.deletion_jobs j ON j.request_id = r.id
    WHERE j.id = p_job AND r.request_type = 'erasure' AND r.status = 'in_progress'
      AND r.assigned_to = v_actor FOR UPDATE OF r;
  IF NOT FOUND THEN RAISE EXCEPTION 'assigned erasure job required' USING ERRCODE = '42501'; END IF;
  SELECT * INTO v_job FROM privacy.deletion_jobs WHERE id = p_job FOR UPDATE;
  PERFORM 1 FROM workspace.users WHERE id = v_job.user_id AND erased_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'account already erased' USING ERRCODE = '23514'; END IF;
  IF v_job.job_type <> 'account_data' OR v_job.status NOT IN ('pending', 'failed') OR
     EXISTS (SELECT 1 FROM privacy.deletion_jobs held
       WHERE held.user_id = v_job.user_id AND held.job_type <> 'external_processor_data'
         AND held.status <> 'completed' AND held.retain_until > clock_timestamp()) THEN
    RAISE EXCEPTION 'invalid or retained account job' USING ERRCODE = '23514';
  END IF;
  IF NULLIF(btrim(p_review_reference), '') IS NULL THEN
    RAISE EXCEPTION 'shared/unattributed content review reference required' USING ERRCODE = '22023';
  END IF;
  -- Never cascade-delete collaborators' work or silently retain personal content.
  -- Operators must transfer/delete owned workspaces and remediate contributions first.
  IF EXISTS (SELECT 1 FROM workspace.workspaces WHERE owner_id = v_job.user_id) OR
     EXISTS (SELECT 1 FROM workspace.projects WHERE created_by = v_job.user_id) OR
     EXISTS (SELECT 1 FROM workspace.file_revisions WHERE created_by = v_job.user_id) OR
     EXISTS (SELECT 1 FROM orchestration.agent_runs
              WHERE user_id = v_job.user_id AND status IN ('pending', 'running')) OR
     EXISTS (SELECT 1 FROM build.builds b JOIN orchestration.agent_runs r ON r.id = b.run_id
              WHERE r.user_id = v_job.user_id AND b.status IN ('pending', 'running')) THEN
    RAISE EXCEPTION 'ownership, contributions or live execution require remediation' USING ERRCODE = '23514';
  END IF;
  -- Physically remove execution data and consent payloads, not just a deleted flag.
  DELETE FROM build.builds WHERE run_id IN (
    SELECT id FROM orchestration.agent_runs WHERE user_id = v_job.user_id);
  DELETE FROM orchestration.agent_runs WHERE user_id = v_job.user_id;
  DELETE FROM privacy.consent_records WHERE user_id = v_job.user_id;
  DELETE FROM workspace.workspace_members WHERE user_id = v_job.user_id;
  UPDATE privacy.privacy_requests SET description = NULL, resolution_notes = NULL
    WHERE user_id = v_job.user_id;
  UPDATE workspace.users SET email = id::text || '@erased.invalid', full_name = NULL,
    password_hash = NULL, is_active = false, erased_at = clock_timestamp()
    WHERE id = v_job.user_id;
  UPDATE privacy.deletion_jobs SET status = 'completed', attempt_count = attempt_count + 1,
    started_at = clock_timestamp(), completed_at = clock_timestamp(),
    review_reference = p_review_reference, error_message = NULL WHERE id = p_job;
  -- UUID stubs and minimal compliance evidence remain because existing FKs RESTRICT.
END;
$$;

REVOKE ALL ON FUNCTION privacy.require_identity(boolean), privacy.prevent_reactivation(),
  privacy.audit_change(), privacy.record_consent(text,text,text,boolean),
  privacy.submit_request(text,text), privacy.transition_request(uuid,text,text),
  privacy.export_personal_data(uuid), privacy.correct_profile(uuid,text,text),
  privacy.plan_erasure(uuid), privacy.set_retention(uuid,timestamptz,text),
  privacy.advance_processor_deletion(uuid,text,text), privacy.erase_account(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION privacy.record_consent(text,text,text,boolean),
  privacy.submit_request(text,text), privacy.transition_request(uuid,text,text),
  privacy.export_personal_data(uuid), privacy.correct_profile(uuid,text,text),
  privacy.plan_erasure(uuid), privacy.set_retention(uuid,timestamptz,text),
  privacy.advance_processor_deletion(uuid,text,text), privacy.erase_account(uuid,text)
  TO site_studio_runtime;

COMMIT;
