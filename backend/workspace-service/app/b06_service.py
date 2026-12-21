"""B06 workspace and project lifecycle (authenticated).

All writes run inside one runtime transaction under the authenticated identity
and RLS. Workspace bootstrap creates the workspace, the owner membership and
optionally the first project with an initial empty snapshot atomically.
"""
from datetime import datetime, timezone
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
                   dsn: str | None = None) -> dict:
    """Create a project plus an initial empty source snapshot, atomically.

    Returns real project and revision (snapshot) identifiers.
    """
    user_id = _canonical_id(user_id)
    workspace_id = _canonical_id(workspace_id)
    if not name.strip():
        raise HTTPException(status_code=422, detail="Invalid request")
    with runtime_session(user_id, dsn) as conn:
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


def list_projects(user_id: str, dsn: str | None = None) -> list[dict]:
    with runtime_session(user_id, dsn) as conn:
        rows = conn.execute(
            "SELECT id, workspace_id, created_by, name, description, framework, "
            "status, created_at, updated_at FROM workspace.projects "
            "ORDER BY updated_at DESC, id"
        ).fetchall()
    return [
        {"id": str(r[0]), "workspace_id": str(r[1]), "created_by": str(r[2]),
         "name": r[3], "description": r[4], "framework": r[5], "status": r[6],
         "created_at": r[7], "updated_at": r[8]} for r in rows
    ]


def get_project(user_id: str, project_id: str, dsn: str | None = None) -> dict:
    project_id = _canonical_id(project_id)
    with runtime_session(user_id, dsn) as conn:
        row = conn.execute(
            "SELECT id, workspace_id, created_by, name, description, framework, "
            "status, created_at, updated_at FROM workspace.projects WHERE id = %s",
            (project_id,),
        ).fetchone()
    if row is None:
        raise _NOT_FOUND
    return {
        "id": str(row[0]), "workspace_id": str(row[1]), "created_by": str(row[2]),
        "name": row[3], "description": row[4], "framework": row[5], "status": row[6],
        "created_at": row[7], "updated_at": row[8],
    }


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
