-- 0001_baseline.sql
-- PostgreSQL 16-compatible baseline derived from backend/db/schema.sql (original preserved byte-for-byte).
-- Source SHA256: 2BD0214F73224C15FDEEE8836ADE5F78E7045F2970325D49B841C0AF3A0E5239
-- Changes (confirmed PG16 compatibility / dump-artifact only):
--   - removed: SET transaction_timeout = 0; (PG17+ only)
--   - removed: \restrict / \unrestrict pg_dump meta-commands (non-SQL dump artifacts)
-- All schemas, tables, constraints, indexes, and relationships preserved.
--
-- PostgreSQL database dump
--


-- Dumped from database version 19.0
-- Dumped by pg_dump version 19.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: build; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA build;


--
-- Name: orchestration; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA orchestration;


--
-- Name: privacy; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA privacy;


--
-- Name: workspace; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA workspace;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: build_diagnostics; Type: TABLE; Schema: build; Owner: -
--

CREATE TABLE build.build_diagnostics (
    id bigint NOT NULL,
    build_id uuid NOT NULL,
    severity character varying(20) NOT NULL,
    source character varying(50) NOT NULL,
    message text NOT NULL,
    file_path text,
    line_number integer,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_diagnostic_line_number CHECK (((line_number IS NULL) OR (line_number > 0))),
    CONSTRAINT valid_diagnostic_severity CHECK (((severity)::text = ANY ((ARRAY['error'::character varying, 'warning'::character varying, 'info'::character varying])::text[])))
);


--
-- Name: build_diagnostics_id_seq; Type: SEQUENCE; Schema: build; Owner: -
--

ALTER TABLE build.build_diagnostics ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME build.build_diagnostics_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: builds; Type: TABLE; Schema: build; Owner: -
--

CREATE TABLE build.builds (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    run_id uuid,
    status character varying(30) DEFAULT 'pending'::character varying NOT NULL,
    preview_url text,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_build_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'running'::character varying, 'succeeded'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT valid_build_timestamps CHECK (((completed_at IS NULL) OR (started_at IS NULL) OR (completed_at >= started_at)))
);


--
-- Name: schema_migrations; Type: TABLE; Schema: build; Owner: -
--

CREATE TABLE build.schema_migrations (
    id bigint NOT NULL,
    project_id uuid NOT NULL,
    version character varying(100) NOT NULL,
    description text,
    migration_type character varying(30) NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL,
    execution_time_ms integer,
    CONSTRAINT valid_execution_time CHECK (((execution_time_ms IS NULL) OR (execution_time_ms >= 0))),
    CONSTRAINT valid_migration_type CHECK (((migration_type)::text = ANY ((ARRAY['create'::character varying, 'alter'::character varying, 'drop'::character varying])::text[])))
);


--
-- Name: schema_migrations_id_seq; Type: SEQUENCE; Schema: build; Owner: -
--

ALTER TABLE build.schema_migrations ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME build.schema_migrations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_runs; Type: TABLE; Schema: orchestration; Owner: -
--

CREATE TABLE orchestration.agent_runs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    user_id uuid NOT NULL,
    prompt text NOT NULL,
    status character varying(30) DEFAULT 'pending'::character varying NOT NULL,
    graph_state jsonb DEFAULT '{}'::jsonb,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT valid_agent_run_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'running'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[])))
);


--
-- Name: run_events; Type: TABLE; Schema: orchestration; Owner: -
--

CREATE TABLE orchestration.run_events (
    id bigint NOT NULL,
    run_id uuid NOT NULL,
    event_type character varying(100) NOT NULL,
    event_data jsonb DEFAULT '{}'::jsonb,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: run_events_id_seq; Type: SEQUENCE; Schema: orchestration; Owner: -
--

ALTER TABLE orchestration.run_events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME orchestration.run_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: consent_records; Type: TABLE; Schema: privacy; Owner: -
--

CREATE TABLE privacy.consent_records (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    purpose character varying(100) NOT NULL,
    consent_version character varying(50) NOT NULL,
    status character varying(20) NOT NULL,
    consented_at timestamp with time zone,
    withdrawn_at timestamp with time zone,
    source character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_consent_status CHECK (((status)::text = ANY ((ARRAY['granted'::character varying, 'withdrawn'::character varying])::text[]))),
    CONSTRAINT valid_consent_timestamps CHECK (((((status)::text = 'granted'::text) AND (consented_at IS NOT NULL) AND (withdrawn_at IS NULL)) OR (((status)::text = 'withdrawn'::text) AND (consented_at IS NOT NULL) AND (withdrawn_at IS NOT NULL) AND (withdrawn_at >= consented_at))))
);


--
-- Name: deletion_jobs; Type: TABLE; Schema: privacy; Owner: -
--

CREATE TABLE privacy.deletion_jobs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    request_id uuid NOT NULL,
    user_id uuid NOT NULL,
    job_type character varying(50) NOT NULL,
    target_reference text,
    status character varying(30) DEFAULT 'pending'::character varying NOT NULL,
    attempt_count integer DEFAULT 0 NOT NULL,
    error_message text,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    CONSTRAINT valid_deletion_job_attempt_count CHECK ((attempt_count >= 0)),
    CONSTRAINT valid_deletion_job_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'running'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT valid_deletion_job_timestamps CHECK (((completed_at IS NULL) OR (started_at IS NULL) OR (completed_at >= started_at))),
    CONSTRAINT valid_deletion_job_type CHECK (((job_type)::text = ANY ((ARRAY['account_data'::character varying, 'project_files'::character varying, 'ai_execution_data'::character varying, 'external_processor_data'::character varying])::text[])))
);


--
-- Name: privacy_audit_logs; Type: TABLE; Schema: privacy; Owner: -
--

CREATE TABLE privacy.privacy_audit_logs (
    id bigint NOT NULL,
    actor_id uuid,
    action character varying(100) NOT NULL,
    resource_type character varying(50) NOT NULL,
    resource_id text,
    request_id uuid,
    deletion_job_id uuid,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: privacy_audit_logs_id_seq; Type: SEQUENCE; Schema: privacy; Owner: -
--

ALTER TABLE privacy.privacy_audit_logs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME privacy.privacy_audit_logs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: privacy_requests; Type: TABLE; Schema: privacy; Owner: -
--

CREATE TABLE privacy.privacy_requests (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    request_type character varying(30) NOT NULL,
    description text,
    status character varying(30) DEFAULT 'submitted'::character varying NOT NULL,
    submitted_at timestamp with time zone DEFAULT now() NOT NULL,
    assigned_to uuid,
    resolved_at timestamp with time zone,
    resolution_notes text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_privacy_request_resolution CHECK (((((status)::text = ANY ((ARRAY['resolved'::character varying, 'rejected'::character varying])::text[])) AND (resolved_at IS NOT NULL)) OR (((status)::text <> ALL ((ARRAY['resolved'::character varying, 'rejected'::character varying])::text[])) AND (resolved_at IS NULL)))),
    CONSTRAINT valid_privacy_request_status CHECK (((status)::text = ANY ((ARRAY['submitted'::character varying, 'under_review'::character varying, 'in_progress'::character varying, 'resolved'::character varying, 'rejected'::character varying])::text[]))),
    CONSTRAINT valid_privacy_request_type CHECK (((request_type)::text = ANY ((ARRAY['access'::character varying, 'correction'::character varying, 'erasure'::character varying, 'withdraw_consent'::character varying, 'grievance'::character varying])::text[])))
);


--
-- Name: processor_registry; Type: TABLE; Schema: privacy; Owner: -
--

CREATE TABLE privacy.processor_registry (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    processor_name character varying(200) NOT NULL,
    service_type character varying(100) NOT NULL,
    contact_email character varying(255),
    website_url text,
    data_categories jsonb DEFAULT '[]'::jsonb NOT NULL,
    processing_purpose text NOT NULL,
    country character varying(100),
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT valid_processor_data_categories CHECK ((jsonb_typeof(data_categories) = 'array'::text))
);


--
-- Name: file_revisions; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.file_revisions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    file_id uuid NOT NULL,
    revision_number integer NOT NULL,
    content text,
    storage_uri text,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT revision_content_or_storage CHECK (((content IS NOT NULL) OR (storage_uri IS NOT NULL))),
    CONSTRAINT valid_revision_number CHECK ((revision_number > 0))
);


--
-- Name: project_files; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.project_files (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id uuid NOT NULL,
    file_path text NOT NULL,
    content text,
    storage_uri text,
    mime_type character varying(100),
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT file_content_or_storage CHECK (((content IS NOT NULL) OR (storage_uri IS NOT NULL)))
);


--
-- Name: projects; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.projects (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    workspace_id uuid NOT NULL,
    created_by uuid NOT NULL,
    name character varying(200) NOT NULL,
    description text,
    framework character varying(50),
    status character varying(30) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT valid_project_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'archived'::character varying, 'deleted'::character varying])::text[])))
);


--
-- Name: users; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    email character varying(255) NOT NULL,
    full_name character varying(150),
    password_hash text,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: workspace_members; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.workspace_members (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    workspace_id uuid NOT NULL,
    user_id uuid NOT NULL,
    role character varying(30) DEFAULT 'member'::character varying NOT NULL,
    joined_at timestamp with time zone DEFAULT now(),
    CONSTRAINT valid_member_role CHECK (((role)::text = ANY ((ARRAY['owner'::character varying, 'admin'::character varying, 'member'::character varying])::text[])))
);


--
-- Name: workspaces; Type: TABLE; Schema: workspace; Owner: -
--

CREATE TABLE workspace.workspaces (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name character varying(150) NOT NULL,
    owner_id uuid NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: build_diagnostics build_diagnostics_pkey; Type: CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.build_diagnostics
    ADD CONSTRAINT build_diagnostics_pkey PRIMARY KEY (id);


--
-- Name: builds builds_pkey; Type: CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.builds
    ADD CONSTRAINT builds_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations unique_project_migration_version; Type: CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.schema_migrations
    ADD CONSTRAINT unique_project_migration_version UNIQUE (project_id, version);


--
-- Name: agent_runs agent_runs_pkey; Type: CONSTRAINT; Schema: orchestration; Owner: -
--

ALTER TABLE ONLY orchestration.agent_runs
    ADD CONSTRAINT agent_runs_pkey PRIMARY KEY (id);


--
-- Name: run_events run_events_pkey; Type: CONSTRAINT; Schema: orchestration; Owner: -
--

ALTER TABLE ONLY orchestration.run_events
    ADD CONSTRAINT run_events_pkey PRIMARY KEY (id);


--
-- Name: consent_records consent_records_pkey; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.consent_records
    ADD CONSTRAINT consent_records_pkey PRIMARY KEY (id);


--
-- Name: deletion_jobs deletion_jobs_pkey; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.deletion_jobs
    ADD CONSTRAINT deletion_jobs_pkey PRIMARY KEY (id);


--
-- Name: privacy_audit_logs privacy_audit_logs_pkey; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_audit_logs
    ADD CONSTRAINT privacy_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: privacy_requests privacy_requests_pkey; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_requests
    ADD CONSTRAINT privacy_requests_pkey PRIMARY KEY (id);


--
-- Name: processor_registry processor_registry_pkey; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.processor_registry
    ADD CONSTRAINT processor_registry_pkey PRIMARY KEY (id);


--
-- Name: processor_registry unique_processor_name; Type: CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.processor_registry
    ADD CONSTRAINT unique_processor_name UNIQUE (processor_name);


--
-- Name: file_revisions file_revisions_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.file_revisions
    ADD CONSTRAINT file_revisions_pkey PRIMARY KEY (id);


--
-- Name: project_files project_files_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.project_files
    ADD CONSTRAINT project_files_pkey PRIMARY KEY (id);


--
-- Name: projects projects_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.projects
    ADD CONSTRAINT projects_pkey PRIMARY KEY (id);


--
-- Name: file_revisions unique_file_revision; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.file_revisions
    ADD CONSTRAINT unique_file_revision UNIQUE (file_id, revision_number);


--
-- Name: project_files unique_project_file_path; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.project_files
    ADD CONSTRAINT unique_project_file_path UNIQUE (project_id, file_path);


--
-- Name: workspace_members unique_workspace_member; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspace_members
    ADD CONSTRAINT unique_workspace_member UNIQUE (workspace_id, user_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: workspace_members workspace_members_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspace_members
    ADD CONSTRAINT workspace_members_pkey PRIMARY KEY (id);


--
-- Name: workspaces workspaces_pkey; Type: CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspaces
    ADD CONSTRAINT workspaces_pkey PRIMARY KEY (id);


--
-- Name: idx_build_diagnostics_build_id; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_build_diagnostics_build_id ON build.build_diagnostics USING btree (build_id);


--
-- Name: idx_build_diagnostics_created_at; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_build_diagnostics_created_at ON build.build_diagnostics USING btree (created_at);


--
-- Name: idx_build_diagnostics_severity; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_build_diagnostics_severity ON build.build_diagnostics USING btree (severity);


--
-- Name: idx_builds_project_id; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_builds_project_id ON build.builds USING btree (project_id);


--
-- Name: idx_builds_run_id; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_builds_run_id ON build.builds USING btree (run_id);


--
-- Name: idx_builds_status; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_builds_status ON build.builds USING btree (status);


--
-- Name: idx_schema_migrations_applied_at; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_schema_migrations_applied_at ON build.schema_migrations USING btree (applied_at);


--
-- Name: idx_schema_migrations_project_id; Type: INDEX; Schema: build; Owner: -
--

CREATE INDEX idx_schema_migrations_project_id ON build.schema_migrations USING btree (project_id);


--
-- Name: idx_agent_runs_project_id; Type: INDEX; Schema: orchestration; Owner: -
--

CREATE INDEX idx_agent_runs_project_id ON orchestration.agent_runs USING btree (project_id);


--
-- Name: idx_agent_runs_status; Type: INDEX; Schema: orchestration; Owner: -
--

CREATE INDEX idx_agent_runs_status ON orchestration.agent_runs USING btree (status);


--
-- Name: idx_agent_runs_user_id; Type: INDEX; Schema: orchestration; Owner: -
--

CREATE INDEX idx_agent_runs_user_id ON orchestration.agent_runs USING btree (user_id);


--
-- Name: idx_run_events_run_id; Type: INDEX; Schema: orchestration; Owner: -
--

CREATE INDEX idx_run_events_run_id ON orchestration.run_events USING btree (run_id);


--
-- Name: idx_consent_records_purpose; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_consent_records_purpose ON privacy.consent_records USING btree (purpose);


--
-- Name: idx_consent_records_status; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_consent_records_status ON privacy.consent_records USING btree (status);


--
-- Name: idx_consent_records_user_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_consent_records_user_id ON privacy.consent_records USING btree (user_id);


--
-- Name: idx_deletion_jobs_job_type; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_deletion_jobs_job_type ON privacy.deletion_jobs USING btree (job_type);


--
-- Name: idx_deletion_jobs_request_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_deletion_jobs_request_id ON privacy.deletion_jobs USING btree (request_id);


--
-- Name: idx_deletion_jobs_status; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_deletion_jobs_status ON privacy.deletion_jobs USING btree (status);


--
-- Name: idx_deletion_jobs_user_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_deletion_jobs_user_id ON privacy.deletion_jobs USING btree (user_id);


--
-- Name: idx_privacy_audit_action; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_audit_action ON privacy.privacy_audit_logs USING btree (action);


--
-- Name: idx_privacy_audit_actor_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_audit_actor_id ON privacy.privacy_audit_logs USING btree (actor_id);


--
-- Name: idx_privacy_audit_created_at; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_audit_created_at ON privacy.privacy_audit_logs USING btree (created_at);


--
-- Name: idx_privacy_audit_request_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_audit_request_id ON privacy.privacy_audit_logs USING btree (request_id);


--
-- Name: idx_privacy_audit_resource; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_audit_resource ON privacy.privacy_audit_logs USING btree (resource_type, resource_id);


--
-- Name: idx_privacy_requests_assigned_to; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_requests_assigned_to ON privacy.privacy_requests USING btree (assigned_to);


--
-- Name: idx_privacy_requests_request_type; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_requests_request_type ON privacy.privacy_requests USING btree (request_type);


--
-- Name: idx_privacy_requests_status; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_requests_status ON privacy.privacy_requests USING btree (status);


--
-- Name: idx_privacy_requests_user_id; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_privacy_requests_user_id ON privacy.privacy_requests USING btree (user_id);


--
-- Name: idx_processor_registry_is_active; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_processor_registry_is_active ON privacy.processor_registry USING btree (is_active);


--
-- Name: idx_processor_registry_service_type; Type: INDEX; Schema: privacy; Owner: -
--

CREATE INDEX idx_processor_registry_service_type ON privacy.processor_registry USING btree (service_type);


--
-- Name: idx_file_revisions_file_id; Type: INDEX; Schema: workspace; Owner: -
--

CREATE INDEX idx_file_revisions_file_id ON workspace.file_revisions USING btree (file_id);


--
-- Name: idx_project_files_project_id; Type: INDEX; Schema: workspace; Owner: -
--

CREATE INDEX idx_project_files_project_id ON workspace.project_files USING btree (project_id);


--
-- Name: idx_projects_created_by; Type: INDEX; Schema: workspace; Owner: -
--

CREATE INDEX idx_projects_created_by ON workspace.projects USING btree (created_by);


--
-- Name: idx_projects_workspace_id; Type: INDEX; Schema: workspace; Owner: -
--

CREATE INDEX idx_projects_workspace_id ON workspace.projects USING btree (workspace_id);


--
-- Name: builds fk_build_agent_run; Type: FK CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.builds
    ADD CONSTRAINT fk_build_agent_run FOREIGN KEY (run_id) REFERENCES orchestration.agent_runs(id) ON DELETE SET NULL;


--
-- Name: builds fk_build_project; Type: FK CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.builds
    ADD CONSTRAINT fk_build_project FOREIGN KEY (project_id) REFERENCES workspace.projects(id) ON DELETE CASCADE;


--
-- Name: build_diagnostics fk_diagnostic_build; Type: FK CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.build_diagnostics
    ADD CONSTRAINT fk_diagnostic_build FOREIGN KEY (build_id) REFERENCES build.builds(id) ON DELETE CASCADE;


--
-- Name: schema_migrations fk_schema_migration_project; Type: FK CONSTRAINT; Schema: build; Owner: -
--

ALTER TABLE ONLY build.schema_migrations
    ADD CONSTRAINT fk_schema_migration_project FOREIGN KEY (project_id) REFERENCES workspace.projects(id) ON DELETE CASCADE;


--
-- Name: agent_runs fk_agent_run_project; Type: FK CONSTRAINT; Schema: orchestration; Owner: -
--

ALTER TABLE ONLY orchestration.agent_runs
    ADD CONSTRAINT fk_agent_run_project FOREIGN KEY (project_id) REFERENCES workspace.projects(id) ON DELETE CASCADE;


--
-- Name: agent_runs fk_agent_run_user; Type: FK CONSTRAINT; Schema: orchestration; Owner: -
--

ALTER TABLE ONLY orchestration.agent_runs
    ADD CONSTRAINT fk_agent_run_user FOREIGN KEY (user_id) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- Name: run_events fk_run_event; Type: FK CONSTRAINT; Schema: orchestration; Owner: -
--

ALTER TABLE ONLY orchestration.run_events
    ADD CONSTRAINT fk_run_event FOREIGN KEY (run_id) REFERENCES orchestration.agent_runs(id) ON DELETE CASCADE;


--
-- Name: privacy_audit_logs fk_audit_actor; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_audit_logs
    ADD CONSTRAINT fk_audit_actor FOREIGN KEY (actor_id) REFERENCES workspace.users(id) ON DELETE SET NULL;


--
-- Name: privacy_audit_logs fk_audit_deletion_job; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_audit_logs
    ADD CONSTRAINT fk_audit_deletion_job FOREIGN KEY (deletion_job_id) REFERENCES privacy.deletion_jobs(id) ON DELETE SET NULL;


--
-- Name: privacy_audit_logs fk_audit_privacy_request; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_audit_logs
    ADD CONSTRAINT fk_audit_privacy_request FOREIGN KEY (request_id) REFERENCES privacy.privacy_requests(id) ON DELETE SET NULL;


--
-- Name: consent_records fk_consent_user; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.consent_records
    ADD CONSTRAINT fk_consent_user FOREIGN KEY (user_id) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- Name: deletion_jobs fk_deletion_job_request; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.deletion_jobs
    ADD CONSTRAINT fk_deletion_job_request FOREIGN KEY (request_id) REFERENCES privacy.privacy_requests(id) ON DELETE RESTRICT;


--
-- Name: deletion_jobs fk_deletion_job_user; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.deletion_jobs
    ADD CONSTRAINT fk_deletion_job_user FOREIGN KEY (user_id) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- Name: privacy_requests fk_privacy_request_assignee; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_requests
    ADD CONSTRAINT fk_privacy_request_assignee FOREIGN KEY (assigned_to) REFERENCES workspace.users(id) ON DELETE SET NULL;


--
-- Name: privacy_requests fk_privacy_request_user; Type: FK CONSTRAINT; Schema: privacy; Owner: -
--

ALTER TABLE ONLY privacy.privacy_requests
    ADD CONSTRAINT fk_privacy_request_user FOREIGN KEY (user_id) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- Name: project_files fk_file_project; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.project_files
    ADD CONSTRAINT fk_file_project FOREIGN KEY (project_id) REFERENCES workspace.projects(id) ON DELETE CASCADE;


--
-- Name: workspace_members fk_member_user; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspace_members
    ADD CONSTRAINT fk_member_user FOREIGN KEY (user_id) REFERENCES workspace.users(id) ON DELETE CASCADE;


--
-- Name: workspace_members fk_member_workspace; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspace_members
    ADD CONSTRAINT fk_member_workspace FOREIGN KEY (workspace_id) REFERENCES workspace.workspaces(id) ON DELETE CASCADE;


--
-- Name: projects fk_project_creator; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.projects
    ADD CONSTRAINT fk_project_creator FOREIGN KEY (created_by) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- Name: projects fk_project_workspace; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.projects
    ADD CONSTRAINT fk_project_workspace FOREIGN KEY (workspace_id) REFERENCES workspace.workspaces(id) ON DELETE CASCADE;


--
-- Name: file_revisions fk_revision_creator; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.file_revisions
    ADD CONSTRAINT fk_revision_creator FOREIGN KEY (created_by) REFERENCES workspace.users(id) ON DELETE SET NULL;


--
-- Name: file_revisions fk_revision_file; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.file_revisions
    ADD CONSTRAINT fk_revision_file FOREIGN KEY (file_id) REFERENCES workspace.project_files(id) ON DELETE CASCADE;


--
-- Name: workspaces fk_workspace_owner; Type: FK CONSTRAINT; Schema: workspace; Owner: -
--

ALTER TABLE ONLY workspace.workspaces
    ADD CONSTRAINT fk_workspace_owner FOREIGN KEY (owner_id) REFERENCES workspace.users(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--


