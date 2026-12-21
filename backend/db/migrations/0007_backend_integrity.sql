-- 0007_backend_integrity.sql
-- Additive B03.1 hardening. Migrations 0001-0006 and schema.sql are unchanged.
BEGIN;

ALTER TABLE orchestration.project_messages
  ADD CONSTRAINT project_messages_pkey PRIMARY KEY (id);
ALTER TABLE orchestration.project_plans
  ADD CONSTRAINT project_plans_pkey PRIMARY KEY (id);
ALTER TABLE workspace.project_snapshots
  ADD CONSTRAINT project_snapshots_pkey PRIMARY KEY (id);

-- Reject malformed, duplicate or conflicting manifest paths before storage.
-- Restoration still recomputes SHA-256 against the pinned revision.
CREATE FUNCTION app.valid_snapshot_manifest(p_manifest jsonb)
RETURNS boolean LANGUAGE plpgsql IMMUTABLE STRICT SET search_path = '' AS $$
DECLARE
  v_entry jsonb;
  v_path text;
  v_paths text[] := ARRAY[]::text[];
BEGIN
  IF pg_catalog.jsonb_typeof(p_manifest) <> 'array' THEN
    RETURN false;
  END IF;
  FOR v_entry IN SELECT e.value FROM pg_catalog.jsonb_array_elements(p_manifest) AS e LOOP
    IF pg_catalog.jsonb_typeof(v_entry) IS DISTINCT FROM 'object'
       OR pg_catalog.jsonb_typeof(v_entry->'path') IS DISTINCT FROM 'string'
       OR NULLIF(v_entry->>'path', '') IS NULL
       OR pg_catalog.jsonb_typeof(v_entry->'revision') IS DISTINCT FROM 'number'
       OR pg_catalog.jsonb_typeof(v_entry->'sha256') IS DISTINCT FROM 'string' THEN
      RETURN false;
    END IF;
    IF (v_entry->>'revision')::numeric < 1
       OR (v_entry->>'revision')::numeric
          <> pg_catalog.floor((v_entry->>'revision')::numeric)
       OR COALESCE(v_entry->>'sha256', '') !~ '^[0-9a-f]{64}$' THEN
      RETURN false;
    END IF;
    v_path := lower(v_entry->>'path');
    IF EXISTS (
      SELECT 1 FROM pg_catalog.unnest(v_paths) AS old
      WHERE old = v_path
         OR left(old, length(v_path) + 1) = v_path || '/'
         OR left(v_path, length(old) + 1) = old || '/') THEN
      RETURN false;
    END IF;
    v_paths := v_paths || v_path;
  END LOOP;
  RETURN true;
END;
$$;
REVOKE ALL ON FUNCTION app.valid_snapshot_manifest(jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.valid_snapshot_manifest(jsonb) TO site_studio_runtime;
ALTER TABLE workspace.project_snapshots
  ADD CONSTRAINT valid_snapshot_manifest_entries
  CHECK (app.valid_snapshot_manifest(manifest));

-- Conversation, approvals and snapshots are append-only at the SQL boundary.
REVOKE UPDATE, DELETE ON orchestration.project_messages,
  orchestration.project_plans, workspace.project_snapshots FROM site_studio_runtime;

-- A build may be linked once. Snapshot deletion (including erasure) still
-- clears the FK column; a client or runtime caller cannot rewrite provenance.
CREATE FUNCTION build.protect_source_snapshot()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF OLD.source_snapshot_id IS NOT NULL
     AND NEW.source_snapshot_id IS DISTINCT FROM OLD.source_snapshot_id THEN
    IF NEW.source_snapshot_id IS NULL AND NOT EXISTS (
      SELECT 1 FROM workspace.project_snapshots WHERE id = OLD.source_snapshot_id) THEN
      RETURN NULL;
    END IF;
    RAISE EXCEPTION 'source snapshot provenance is immutable' USING ERRCODE = '23514';
  END IF;
  RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION build.protect_source_snapshot() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION build.protect_source_snapshot() TO site_studio_runtime;
CREATE TRIGGER builds_source_snapshot_immutable
  AFTER UPDATE OF source_snapshot_id ON build.builds
  FOR EACH ROW EXECUTE FUNCTION build.protect_source_snapshot();

-- Extend the existing erasure workflow to B03 content. Manifest entries hold
-- hashes, not source text; deleting the snapshot rows removes their metadata.
CREATE OR REPLACE FUNCTION privacy.erase_account(p_job uuid, p_review_reference text)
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
  IF EXISTS (SELECT 1 FROM workspace.workspaces WHERE owner_id = v_job.user_id) OR
     EXISTS (SELECT 1 FROM workspace.projects WHERE created_by = v_job.user_id) OR
     EXISTS (SELECT 1 FROM workspace.file_revisions WHERE created_by = v_job.user_id) OR
     EXISTS (SELECT 1 FROM orchestration.agent_runs
              WHERE user_id = v_job.user_id AND status IN ('pending', 'running')) OR
     EXISTS (SELECT 1 FROM build.builds b JOIN orchestration.agent_runs r ON r.id = b.run_id
              WHERE r.user_id = v_job.user_id AND b.status IN ('pending', 'running')) THEN
    RAISE EXCEPTION 'ownership, contributions or live execution require remediation' USING ERRCODE = '23514';
  END IF;
  -- Physically remove execution data and personal B03 payloads.
  DELETE FROM orchestration.project_messages WHERE user_id = v_job.user_id;
  DELETE FROM orchestration.project_plans WHERE approved_by = v_job.user_id;
  DELETE FROM workspace.project_snapshots WHERE created_by = v_job.user_id;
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
END;
$$;

COMMIT;
