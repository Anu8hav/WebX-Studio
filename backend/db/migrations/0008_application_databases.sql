-- 0008_application_databases.sql
-- Additive generated-application database metadata. Migrations 0001-0007 and schema.sql unchanged.
BEGIN;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'site_studio_app_provisioner') THEN
    CREATE ROLE site_studio_app_provisioner LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
      NOCREATEDB NOCREATEROLE;
  END IF;
END;
$$;
ALTER ROLE site_studio_app_provisioner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE site_studio_app_provisioner SET search_path = app, workspace, build, public;
GRANT USAGE ON SCHEMA app, workspace, build TO site_studio_app_provisioner;

CREATE TABLE workspace.application_databases (
    project_id uuid PRIMARY KEY,
    database_name text NOT NULL,
    role_name text NOT NULL,
    secret_ref text,
    status text DEFAULT 'pending'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT application_databases_project_fkey FOREIGN KEY (project_id)
      REFERENCES workspace.projects(id) ON DELETE RESTRICT,
    CONSTRAINT application_databases_database_name_key UNIQUE (database_name),
    CONSTRAINT application_databases_role_name_key UNIQUE (role_name),
    CONSTRAINT application_databases_name_valid
      CHECK (database_name ~ '^[a-z][a-z0-9_]{2,62}$'),
    CONSTRAINT application_databases_role_valid
      CHECK (role_name ~ '^[a-z][a-z0-9_]{2,62}$'),
    -- Opaque reference only: no whitespace, assignment syntax or inline secret.
    CONSTRAINT application_databases_secret_ref_valid
      CHECK (secret_ref IS NULL OR (
        secret_ref = btrim(secret_ref)
        AND length(secret_ref) BETWEEN 1 AND 255
        AND secret_ref ~ '^[A-Za-z0-9][A-Za-z0-9._:/-]*$')),
    CONSTRAINT application_databases_status_valid
      CHECK (status IN ('pending', 'provisioning', 'ready', 'failed', 'deleting', 'deleted')),
    CONSTRAINT application_databases_ready_secret_required
      CHECK (status NOT IN ('ready', 'deleting') OR secret_ref IS NOT NULL)
);

-- Lifecycle is server-enforced. Names and project binding never change after insert.
CREATE FUNCTION workspace.validate_application_database_lifecycle()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  NEW.updated_at := clock_timestamp();
  IF TG_OP = 'INSERT' THEN
    RETURN NEW;
  END IF;
  IF NEW.project_id IS DISTINCT FROM OLD.project_id
     OR NEW.database_name IS DISTINCT FROM OLD.database_name
     OR NEW.role_name IS DISTINCT FROM OLD.role_name THEN
    RAISE EXCEPTION 'application database identity is immutable' USING ERRCODE = '23514';
  END IF;
  IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
       (OLD.status = 'pending' AND NEW.status IN ('provisioning', 'failed', 'deleting'))
    OR (OLD.status = 'provisioning' AND NEW.status IN ('ready', 'failed', 'deleting'))
    OR (OLD.status = 'ready' AND NEW.status IN ('deleting', 'failed'))
    OR (OLD.status = 'failed' AND NEW.status IN ('provisioning', 'deleting'))
    OR (OLD.status = 'deleting' AND NEW.status IN ('deleted', 'failed'))) THEN
    RAISE EXCEPTION 'invalid application database status transition' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION workspace.validate_application_database_lifecycle() FROM PUBLIC;
CREATE TRIGGER application_databases_lifecycle
  BEFORE INSERT OR UPDATE ON workspace.application_databases
  FOR EACH ROW EXECUTE FUNCTION workspace.validate_application_database_lifecycle();

-- RESTRICT stops deletion while a live association exists. A confirmed cleanup
-- moves the row to 'deleted'; this trigger removes it so project deletion passes.
CREATE FUNCTION workspace.protect_application_database_cleanup()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM workspace.application_databases
             WHERE project_id = OLD.id AND status <> 'deleted') THEN
    RAISE EXCEPTION 'application database cleanup required before project deletion'
      USING ERRCODE = '23514';
  END IF;
  DELETE FROM workspace.application_databases
    WHERE project_id = OLD.id AND status = 'deleted';
  RETURN OLD;
END;
$$;
REVOKE ALL ON FUNCTION workspace.protect_application_database_cleanup() FROM PUBLIC;
CREATE TRIGGER projects_application_database_cleanup
  BEFORE DELETE ON workspace.projects
  FOR EACH ROW EXECUTE FUNCTION workspace.protect_application_database_cleanup();

ALTER TABLE workspace.application_databases ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON workspace.application_databases FROM PUBLIC;
GRANT SELECT (project_id, database_name, role_name, status, created_at, updated_at)
  ON workspace.application_databases TO site_studio_runtime, site_studio_readonly;
GRANT SELECT, INSERT, UPDATE, DELETE ON workspace.application_databases
  TO site_studio_app_provisioner;

-- Reuse existing membership helpers; no admin bypass over private project data.
GRANT EXECUTE ON FUNCTION app.current_user_id(), app.is_active_user(uuid),
  app.is_member(uuid), app.workspace_of_project(uuid) TO site_studio_app_provisioner;

CREATE POLICY application_databases_member_read ON workspace.application_databases FOR SELECT
  USING (app.is_active_user(app.current_user_id())
         AND app.is_member(app.workspace_of_project(project_id)));
CREATE POLICY application_databases_provisioner_write ON workspace.application_databases
  FOR ALL TO site_studio_app_provisioner
  USING (current_user = 'site_studio_app_provisioner'
         AND app.is_active_user(app.current_user_id())
         AND app.is_member(app.workspace_of_project(project_id)))
  WITH CHECK (current_user = 'site_studio_app_provisioner'
         AND app.is_active_user(app.current_user_id())
         AND app.is_member(app.workspace_of_project(project_id)));

-- Sandbox identity is linked to the existing build; no new sandbox table.
ALTER TABLE build.builds ADD COLUMN sandbox_id text;
ALTER TABLE build.builds ADD CONSTRAINT builds_sandbox_id_valid
  CHECK (sandbox_id IS NULL OR (
    sandbox_id = btrim(sandbox_id)
    AND length(sandbox_id) BETWEEN 1 AND 255
    AND sandbox_id !~ '[[:space:]]'));
GRANT SELECT (id, project_id, status, source_snapshot_id, sandbox_id),
  UPDATE (sandbox_id) ON build.builds TO site_studio_app_provisioner;

COMMIT;
