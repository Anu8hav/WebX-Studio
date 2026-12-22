"""B06 workspace and project lifecycle (authenticated).

All writes run inside one runtime transaction under the authenticated identity
and RLS. Workspace bootstrap creates the workspace, the owner membership and
optionally the first project with an initial empty snapshot atomically.
"""
from contextlib import nullcontext
from app.contracts import compute_source_hash_from_entries
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException, status

from app.database import runtime_session

EMPTY_SOURCE_HASH = sha256(b"[]").hexdigest()

_NOT_FOUND = HTTPException(status_code=404, detail="Workspace or project not found")


def _canonical_id(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Invalid request") from None


def bootstrap_workspace(user_id: str, name: str, description: str | None,
                        dsn: str | None = None) -> dict:
    """Create a workspace, make the caller its owner, return the workspace."""
    user_id = _canonical_id(user_id)
    with runtime_session(user_id, dsn) as conn:
        ws_id = conn.execute(
            "SELECT workspace.bootstrap_workspace(%s, %s)",
            (name.strip(), description),
        ).fetchone()[0]
        row = conn.execute(
            "SELECT id, name, description, owner_id, created_at, updated_at "
            "FROM workspace.workspaces WHERE id = %s",
            (ws_id,),
        ).fetchone()
    return {
        "id": str(row[0]), "name": row[1], "description": row[2],
        "owner_id": str(row[3]), "created_at": row[4], "updated_at": row[5],
    }


def create_project(user_id: str, workspace_id: str, name: str,
                   description: str | None, framework: str | None,
                   dsn: str | None = None, *, connection=None) -> dict:
    """Create a project plus an initial empty source snapshot, atomically.

    Returns real project and revision (snapshot) identifiers.
    """
    user_id = _canonical_id(user_id)
    workspace_id = _canonical_id(workspace_id)
    if not name.strip():
        raise HTTPException(status_code=422, detail="Invalid request")
    with (nullcontext(connection) if connection else runtime_session(user_id, dsn)) as conn:
        conn.execute(
            "SELECT pg_advisory_xact_lock(pg_catalog.hashtext(%s))", (workspace_id,)
        )
        project = conn.execute(
            "INSERT INTO workspace.projects "
            "(workspace_id, created_by, name, description, framework) "
            "VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id, workspace_id, created_by, name, description, "
            "framework, status, created_at, updated_at",
            (workspace_id, user_id, name.strip(), description, framework),
        ).fetchone()
        snapshot = conn.execute(
            "INSERT INTO workspace.project_snapshots "
            "(project_id, label, source_revision, manifest, created_by) "
            "VALUES (%s, %s, 1, '[]'::jsonb, %s) "
            "RETURNING id, source_revision",
            (str(project[0]), "initial", user_id),
        ).fetchone()
    return {
        "id": str(project[0]), "workspace_id": str(project[1]),
        "created_by": str(project[2]), "name": project[3],
        "description": project[4], "framework": project[5], "status": project[6],
        "created_at": project[7], "updated_at": project[8],
        "snapshot_id": str(snapshot[0]), "source_revision": snapshot[1],
        "source_hash": EMPTY_SOURCE_HASH,
    }



def list_projects(user_id: str, dsn=None, *, project_id=None, connection=None) -> list[dict]:
    with (nullcontext(connection) if connection else runtime_session(user_id, dsn)) as conn:
        rows = conn.execute("""
            SELECT p.id::text,p.workspace_id::text,p.created_by::text,p.name,p.description,
                   p.framework,p.status,p.created_at,p.updated_at,s.id::text,s.source_revision,s.manifest
            FROM workspace.projects p LEFT JOIN LATERAL (
                SELECT id,source_revision,manifest FROM workspace.project_snapshots
                WHERE project_id=p.id ORDER BY created_at DESC,id DESC LIMIT 1
            ) s ON true WHERE app.is_member(p.workspace_id)
            AND (%s::uuid IS NULL OR p.id=%s) ORDER BY p.updated_at DESC,p.id
        """, (project_id, project_id)).fetchall()
    keys = ("id","workspace_id","created_by","name","description","framework","status",
            "created_at","updated_at","snapshot_id","source_revision")
    return [dict(zip(keys, row), source_hash=compute_source_hash_from_entries(row[-1])
                 if row[-1] is not None else None) for row in rows]


def get_project(user_id: str, project_id: str, dsn=None, *, connection=None) -> dict:
    rows = list_projects(user_id, dsn, project_id=_canonical_id(project_id), connection=connection)
    if not rows:
        raise _NOT_FOUND
    return rows[0]


def update_project(user_id: str, project_id: str, name: str | None,
                   description: str | None, framework: str | None,
                   dsn: str | None = None) -> dict:
    project_id = _canonical_id(project_id)
    updates: list[str] = []
    values: list[object] = []
    if name is not None:
        if not name.strip():
            raise HTTPException(status_code=422, detail="Invalid request")
        updates.append("name = %s"); values.append(name.strip())
    if description is not None:
        updates.append("description = %s"); values.append(description)
    if framework is not None:
        updates.append("framework = %s"); values.append(framework)
    if not updates:
        raise HTTPException(status_code=422, detail="Invalid request")
    values.append(project_id)
    with runtime_session(user_id, dsn) as conn:
        row = conn.execute(
            "UPDATE workspace.projects SET " + ", ".join(updates)
            + ", updated_at = now() WHERE id = %s "
            "RETURNING id, workspace_id, created_by, name, description, "
            "framework, status, created_at, updated_at",
            tuple(values),
        ).fetchone()
    if row is None:
        raise _NOT_FOUND
    return {
        "id": str(row[0]), "workspace_id": str(row[1]), "created_by": str(row[2]),
        "name": row[3], "description": row[4], "framework": row[5], "status": row[6],
        "created_at": row[7], "updated_at": row[8],
    }


def reopen_project(user_id: str, project_id: str, dsn: str | None = None) -> dict:
    project_id = _canonical_id(project_id)
    with runtime_session(user_id, dsn) as conn:
        row = conn.execute(
            "UPDATE workspace.projects SET status = 'active', updated_at = now() "
            "WHERE id = %s AND status <> 'deleted' "
            "RETURNING id, status",
            (project_id,),
        ).fetchone()
    if row is None:
        raise _NOT_FOUND
    return {"id": str(row[0]), "status": row[1]}


def archive_project(user_id: str, project_id: str, dsn: str | None = None) -> dict:
    """Archive without deleting source, database associations or cleanup receipts."""
    project_id = _canonical_id(project_id)
    with runtime_session(user_id, dsn) as conn:
        project = conn.execute(
            "SELECT created_by::text,status,app.member_role(workspace_id) "
            "FROM workspace.projects WHERE id=%s FOR UPDATE", (project_id,),
        ).fetchone()
        if project is None or project[1] == "deleted":
            raise _NOT_FOUND
        if project[0] != user_id and project[2] not in {"owner", "admin"}:
            raise HTTPException(403, "Only the project creator or a workspace owner/admin can archive this project.")
        if conn.execute("SELECT 1 FROM orchestration.agent_runs WHERE project_id=%s "
                        "AND status IN ('pending','running','awaiting_user_approval') LIMIT 1", (project_id,)).fetchone():
            raise HTTPException(409, "Finish or cancel active generation and wait for cleanup before archiving.")
        # Command RLS is actor-only: never assume another member's cleanup is complete.
        if conn.execute("SELECT 1 FROM orchestration.agent_runs WHERE project_id=%s AND user_id<>%s LIMIT 1",
                        (project_id, user_id)).fetchone():
            raise HTTPException(409, "Another member owns run history. Ask that member to archive after verifying cleanup.")
        if conn.execute("""
            SELECT 1 FROM orchestration.integration_commands c
            JOIN orchestration.agent_runs r ON r.id=c.run_id WHERE r.project_id=%s AND (
              (c.kind IN ('cancel','preview_stop') AND (c.status<>'applied' OR c.cleanup_status<>'complete'))
              OR (c.kind='preview_start' AND NOT EXISTS (
                SELECT 1 FROM orchestration.integration_commands stop WHERE stop.run_id=c.run_id
                  AND stop.kind='preview_stop' AND stop.created_at>c.created_at
                  AND stop.status='applied' AND stop.cleanup_status='complete'))
            ) LIMIT 1
        """, (project_id,)).fetchone():
            raise HTTPException(409, "Stop the preview and wait for confirmed sandbox cleanup. Retry cleanup if it failed.")
        if conn.execute("SELECT 1 FROM build.builds WHERE project_id=%s "
                        "AND (status IN ('pending','running') OR sandbox_id IS NOT NULL) LIMIT 1", (project_id,)).fetchone():
            raise HTTPException(409, "A build or sandbox still needs cleanup. Ask the operator to confirm and record cleanup.")
        if conn.execute("SELECT 1 FROM workspace.application_databases WHERE project_id=%s "
                        "AND status IN ('pending','provisioning','deleting')", (project_id,)).fetchone():
            raise HTTPException(409, "Wait for the application database lifecycle operation to finish, then retry archiving.")
        row = conn.execute("UPDATE workspace.projects SET status='archived',updated_at=now() "
                           "WHERE id=%s RETURNING id,status", (project_id,)).fetchone()
    return {"id": str(row[0]), "status": row[1]}
