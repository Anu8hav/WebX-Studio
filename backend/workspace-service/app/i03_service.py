"""I03 agent source persistence APIs.

Workspace remains authoritative for source persistence. Candidate snapshots are
stored separately from approved revisions; promotion writes an immutable
approved revision (project_files + file_revisions + project_snapshot) in one
transaction.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import UUID

from fastapi import HTTPException, status

from app.b03_service import _safe_path, _validate_paths
from app.contracts import (
    CandidateSnapshotPayload,  # noqa: F401  kept for contract alignment
    CommitRevisionRequest,     # noqa: F401  kept for contract alignment
    CommitRevisionResult,
    MAX_PATH_LENGTH,
    compute_source_hash,
)
from app.database import runtime_session

_MAX_CANDIDATE_FILES = 30
_MAX_CANDIDATE_BYTES = 500 * 1024

_CONFLICT = HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Source conflict")
_NOT_FOUND = HTTPException(status_code=404, detail="Candidate or revision not available")


def _canonical_id(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Invalid request") from None


def _validate_candidate_files(files) -> list[dict]:
    if not isinstance(files, list) or not 1 <= len(files) <= _MAX_CANDIDATE_FILES:
        raise HTTPException(status_code=422, detail="Invalid request")
    paths = [item.get("path") if isinstance(item, dict) else None for item in files]
    try:
        safe_by_original = _validate_paths(paths)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid request") from exc
    entries = []
    total = 0
    for item in files:
        if not isinstance(item, dict) or "path" not in item or "content" not in item:
            raise HTTPException(status_code=422, detail="Invalid request")
        content = item["content"]
        if not isinstance(content, str):
            raise HTTPException(status_code=422, detail="Invalid request")
        path = safe_by_original[item["path"]]
        if len(path) > MAX_PATH_LENGTH:
            raise HTTPException(422, "Invalid request")
        digest = sha256(content.encode("utf-8")).hexdigest()
        size = len(content.encode("utf-8"))
        total += size
        entries.append({"path": path, "content": content, "content_hash": digest,
                        "size_bytes": size})
    if total > _MAX_CANDIDATE_BYTES:
        raise HTTPException(status_code=413, detail="Request too large")
    return entries


def create_candidate(user_id: str, project_id: str, payload: dict,
                     dsn: str | None = None, *, delegation=None) -> dict:
    """Store a candidate snapshot separately from approved revisions.

    Returns the server-issued candidate_id.
    """
    user_id = _canonical_id(user_id)
    project_id = _canonical_id(project_id)
    base_revision = _canonical_id(payload["base_revision"])
    run_id = _canonical_id(payload["run_id"])

    entries = _validate_candidate_files(payload.get("files"))
    computed_hash = compute_source_hash(
        [{"path": e["path"], "content": e["content"]} for e in entries]
    )
    if computed_hash != str(payload.get("source_hash", "")):
        raise _CONFLICT

    with runtime_session(user_id, dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(pg_catalog.hashtext(%s))", (project_id,))
        if delegation is not None:
            from app.delegation_service import validate_persisted_delegation
            validate_persisted_delegation(delegation, connection=conn)
        project = conn.execute(
            "SELECT workspace_id FROM workspace.projects WHERE id = %s", (project_id,)
        ).fetchone()
        if project is None:
            raise _NOT_FOUND
        run = conn.execute(
            "SELECT id,base_revision_id,status FROM orchestration.agent_runs WHERE id = %s AND project_id = %s "
            "AND user_id = %s FOR UPDATE",
            (run_id, project_id, user_id),
        ).fetchone()
        if run is None:
            raise _NOT_FOUND
        if run[2] not in {"pending", "running"} or (run[1] is not None and str(run[1]) != base_revision):
            raise _CONFLICT
        base = conn.execute(
            "SELECT id FROM workspace.project_snapshots WHERE id = %s AND project_id = %s",
            (base_revision, project_id),
        ).fetchone()
        if base is None:
            raise _NOT_FOUND
        head = conn.execute("SELECT id FROM workspace.project_snapshots WHERE project_id=%s "
                            "ORDER BY created_at DESC,id DESC LIMIT 1", (project_id,)).fetchone()
        if head is None or str(head[0]) != base_revision:
            raise _CONFLICT
        # A resumed verification can arrive after persistence but before its checkpoint.
        existing = conn.execute(
            "SELECT id FROM workspace.candidate_snapshots WHERE run_id=%s AND project_id=%s "
            "AND created_by=%s AND base_revision=%s AND source_hash=%s AND NOT committed LIMIT 1",
            (run_id, project_id, user_id, base_revision, computed_hash),
        ).fetchone()
        if existing:
            return {"candidate_id": str(existing[0])}
        row = conn.execute(
            "INSERT INTO workspace.candidate_snapshots "
            "(project_id, base_revision, run_id, source_hash, files, "
            "verification_summary, quality_summary, compliance_profile, created_by) "
            "VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s) "
            "RETURNING id",
            (
                project_id, base_revision, run_id, str(payload.get("source_hash", "")),
                json.dumps(entries),
                json.dumps(payload.get("verification_summary") or {}),
                json.dumps(payload.get("quality_summary") or {}),
                json.dumps(payload.get("compliance_profile") or {}),
                user_id,
            ),
        ).fetchone()
    return {"candidate_id": str(row[0])}


def commit_revision(user_id: str, project_id: str, request: dict,
                    dsn: str | None = None) -> CommitRevisionResult:
    """Promote a candidate to an approved revision, atomically.

    Rejects stale revisions (HTTP 409), uncommitted/unknown candidates,
    unapproved runs and source-hash mismatches. approved_by supplied by the
    caller is ignored; the server-recorded committer is the authenticated user.
    """
    user_id = _canonical_id(user_id)
    project_id = _canonical_id(project_id)
    candidate_id = _canonical_id(request["candidate_id"])
    run_id = _canonical_id(request["run_id"])
    expected_revision = _canonical_id(request["expected_revision"])
    if request.get("approved") is not True:
        raise HTTPException(403, "Explicit user approval required")

    with runtime_session(user_id, dsn) as conn:
        conn.execute(
            "SELECT pg_advisory_xact_lock(pg_catalog.hashtext(%s))", (project_id,)
        )
        candidate = conn.execute(
            "SELECT id, base_revision, run_id, source_hash, files, committed, committed_revision_id, created_by "
            "FROM workspace.candidate_snapshots WHERE id = %s AND project_id = %s",
            (candidate_id, project_id),
        ).fetchone()
        if candidate is None:
            raise _NOT_FOUND
        # candidate columns: id(0), base_revision(1), run_id(2), source_hash(3),
        # files(4), committed(5).
        if str(candidate[7]) != user_id:
            raise HTTPException(403, "Candidate approval not authorized")
        # Candidate/run/source-hash binding; approved_by is server-recorded only.
        if str(candidate[2]) != run_id:
            raise _CONFLICT
        if str(candidate[1]) != expected_revision:
            raise _CONFLICT
        if str(candidate[3]) != str(request.get("source_hash", "")):
            raise _CONFLICT
        if candidate[5]:
            if candidate[6] is None:
                raise _CONFLICT
            return CommitRevisionResult(project_id=project_id, revision_id=str(candidate[6]),
                                        source_hash=candidate[3], committed=True)
        run = conn.execute("SELECT status,approval_candidate_id FROM orchestration.agent_runs "
                           "WHERE id=%s AND project_id=%s AND user_id=%s FOR UPDATE",
                           (run_id, project_id, user_id)).fetchone()
        if run is None or run[0] != "awaiting_user_approval" or str(run[1]) != candidate_id:
            raise _CONFLICT
        head = conn.execute(
            "SELECT id FROM workspace.project_snapshots WHERE project_id = %s "
            "ORDER BY created_at DESC, id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        if head is None or str(head[0]) != expected_revision:
            raise _CONFLICT
        files = candidate[4] if isinstance(candidate[4], list) else []
        if str(candidate[3]) != str(request.get("source_hash", "")):
            raise _CONFLICT
        if compute_source_hash([
                {"path": f["path"], "content": f["content"]} for f in files
        ]) != str(request.get("source_hash", "")):
            raise _CONFLICT
        # Mark the candidate promoted (server-recorded approval).
        conn.execute(
            "UPDATE workspace.candidate_snapshots SET committed = true, "
            "committed_at = %s, committed_by = %s WHERE id = %s AND committed = false",
            (datetime.now(timezone.utc), user_id, candidate_id),
        )

        # Write the approved revision: new file revision per file, then snapshot.
        new_rev = conn.execute(
            "SELECT COALESCE(MAX(r.revision_number), 0) + 1 "
            "FROM workspace.file_revisions r "
            "JOIN workspace.project_files f ON f.id = r.file_id "
            "WHERE f.project_id = %s",
            (project_id,),
        ).fetchone()[0]
        manifest = []
        for f in files:
            path = f["path"]; content = f["content"]
            file_row = conn.execute(
                "SELECT id FROM workspace.project_files WHERE project_id = %s "
                "AND file_path = %s",
                (project_id, path),
            ).fetchone()
            if file_row is None:
                file_id = conn.execute(
                    "INSERT INTO workspace.project_files "
                    "(project_id, file_path, content, mime_type) VALUES (%s, %s, %s, %s) "
                    "RETURNING id",
                    (project_id, path, content, _mime_type(path)),
                ).fetchone()[0]
            else:
                file_id = file_row[0]
                conn.execute(
                    "UPDATE workspace.project_files SET content = %s, mime_type = %s, "
                    "updated_at = now() WHERE id = %s",
                    (content, _mime_type(path), file_id),
                )
            conn.execute(
                "INSERT INTO workspace.file_revisions "
                "(file_id, revision_number, content, created_by) "
                "VALUES (%s, %s, %s, %s)",
                (file_id, new_rev, content, user_id),
            )
            manifest.append({"path": path, "revision": new_rev,
                             "sha256": sha256(content.encode("utf-8")).hexdigest()})
        snapshot = conn.execute(
            "INSERT INTO workspace.project_snapshots "
            "(project_id, label, source_revision, manifest, created_by) "
            "VALUES (%s, %s, %s, %s::jsonb, %s) RETURNING id",
            (project_id, "approved revision", new_rev,
             json.dumps(manifest, ensure_ascii=False), user_id),
        ).fetchone()
        conn.execute("UPDATE workspace.candidate_snapshots SET committed_revision_id=%s WHERE id=%s",
                     (snapshot[0], candidate_id))
        conn.execute("UPDATE orchestration.agent_runs SET status='completed',completed_at=now() WHERE id=%s", (run_id,))
    return CommitRevisionResult(
        project_id=project_id, revision_id=str(snapshot[0]),
        source_hash=str(request.get("source_hash", "")), committed=True,
    )


def _mime_type(path: str) -> str:
    from pathlib import PurePosixPath
    return {
        ".js": "text/javascript", ".json": "application/json",
        ".py": "text/x-python", ".sql": "application/sql",
        ".vue": "text/plain", ".md": "text/markdown",
        ".html": "text/html",
    }.get(PurePosixPath(path).suffix.lower(), "text/plain")
