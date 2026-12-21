BEGIN;

CREATE TABLE orchestration.integration_requests (
    actor uuid NOT NULL REFERENCES workspace.users(id) ON DELETE CASCADE,
    route text NOT NULL,
    key_hash text NOT NULL CHECK (key_hash ~ '^[0-9a-f]{64}$'),
    fingerprint text NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    project_id uuid NOT NULL REFERENCES workspace.projects(id) ON DELETE CASCADE,
    resource_id uuid NOT NULL,
    PRIMARY KEY(actor,route,key_hash)
);

-- One current assignment per run. A terminal revocation never undoes rotation.
ALTER TABLE orchestration.run_delegation_grants
    ADD COLUMN terminal_revocation boolean NOT NULL DEFAULT false;
CREATE TABLE orchestration.integration_commands (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor uuid NOT NULL REFERENCES workspace.users(id) ON DELETE CASCADE,
    run_id uuid NOT NULL REFERENCES orchestration.agent_runs(id) ON DELETE CASCADE,
    assignment_id uuid NOT NULL REFERENCES orchestration.run_delegation_grants(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('dispatch','plan_approval','cancel','preview_start','preview_stop')),
    payload jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','applied','failed')),
    cleanup_status text NOT NULL DEFAULT 'pending' CHECK (cleanup_status IN ('pending','complete','failed')),
    attempts int NOT NULL DEFAULT 0,
    due_at timestamptz DEFAULT now(),
    stop_hash text,
    stop_expires timestamptz,
    CHECK (stop_hash IS NULL OR (kind IN ('cancel','preview_stop') AND
        stop_hash ~ '^[0-9a-f]{64}$' AND stop_expires IS NOT NULL))
);
CREATE UNIQUE INDEX integration_singletons ON orchestration.integration_commands(run_id,kind)
    WHERE kind IN ('dispatch','cancel');
CREATE INDEX integration_due ON orchestration.integration_commands(due_at) WHERE due_at IS NOT NULL;
CREATE INDEX integration_by_run ON orchestration.integration_commands(run_id,created_at);

ALTER TABLE orchestration.integration_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration.integration_commands ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON orchestration.integration_requests, orchestration.integration_commands FROM PUBLIC;
GRANT SELECT,INSERT ON orchestration.integration_requests, orchestration.integration_commands TO site_studio_runtime;
GRANT UPDATE (assignment_id,status,cleanup_status,attempts,due_at,stop_hash,stop_expires)
    ON orchestration.integration_commands TO site_studio_runtime;
CREATE POLICY own_requests ON orchestration.integration_requests TO site_studio_runtime
    USING (actor=app.current_user_id() AND EXISTS (SELECT FROM workspace.projects p WHERE p.id=project_id));
-- Stop delivery must survive loss of membership. Only the actor can access its ledger.
CREATE POLICY own_commands ON orchestration.integration_commands TO site_studio_runtime
    USING (actor=app.current_user_id() AND (kind IN ('cancel','preview_stop') OR EXISTS (
        SELECT FROM orchestration.agent_runs r WHERE r.id=run_id AND r.user_id=actor)))
    WITH CHECK (actor=app.current_user_id());

-- Return identifiers only. The dispatcher then enters the actor's runtime transaction.
CREATE FUNCTION app.integration_due() RETURNS TABLE(actor uuid, id uuid)
LANGUAGE sql SECURITY DEFINER SET search_path='' AS $$
    SELECT c.actor,c.id FROM orchestration.integration_commands c
    JOIN orchestration.agent_runs r ON r.id=c.run_id
    JOIN workspace.users u ON u.id=c.actor
    WHERE c.due_at<=now() AND r.user_id=c.actor AND
      (c.kind IN ('cancel','preview_stop') OR (u.is_active AND u.erased_at IS NULL
        AND EXISTS (SELECT FROM workspace.workspace_members m
                    WHERE m.workspace_id=r.workspace_id AND m.user_id=c.actor)))
    ORDER BY c.due_at LIMIT 32
$$;

-- Cleanup is the sole exception to current membership. Never project user data or source.
CREATE FUNCTION app.verify_stop(p_run uuid,p_id uuid,p_service text,p_hash text,p_stop boolean)
RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path='' AS $$
    SELECT jsonb_build_object('command_id',c.id,'run_id',r.id,'project_id',r.project_id,
        'base_revision',r.base_revision_id,'kind',c.kind,'payload',c.payload,'created_at',c.created_at)
    FROM orchestration.integration_commands c JOIN orchestration.agent_runs r ON c.run_id=r.id
    JOIN orchestration.run_delegation_grants g ON g.id=c.assignment_id
    WHERE c.id=p_id AND r.id=p_run AND r.user_id=c.actor AND r.authorized_service=p_service
      AND g.service=p_service AND g.run_id=r.id AND g.grant_kind='run_authorization'
      AND g.project_id=r.project_id AND g.base_revision_id=r.base_revision_id AND g.user_id=r.user_id
      AND ((c.kind='cancel' AND r.status='cancelled') OR c.kind='preview_stop')
      AND c.status<>'applied'
      AND ((p_stop AND c.stop_hash=p_hash AND c.stop_expires>now())
        OR (NOT p_stop AND g.secret_hash=p_hash AND g.expires_at>now()
            AND (g.revoked_at IS NULL OR g.terminal_revocation)))
$$;
REVOKE ALL ON FUNCTION app.integration_due(),app.verify_stop(uuid,uuid,text,text,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.integration_due(),app.verify_stop(uuid,uuid,text,text,boolean) TO site_studio_runtime;
COMMIT;
