"""B03 backend integration: project state, snapshots and restoration adapter."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import PurePosixPath
from typing import Protocol

import psycopg

from app.config import get_settings

BLOCKED_DIRS = {".git", ".next", ".pytest_cache", ".venv", "__pycache__", "dist", "node_modules", "venv"}
BLOCKED_NAMES = {".env", ".ds_store", ".npmrc", ".pypirc"}


class AgentAdapter(Protocol):
    """Loosely coupled boundary for a future Srudeep implementation."""

    def restore(self, payload: dict) -> dict: ...


class DeterministicAgentAdapter:
    """Fixture adapter: validates the restoration payload without external calls."""

    def restore(self, payload: dict) -> dict:
        required = {"project_id", "snapshot_id", "source_revision", "files", "conversation", "approved_plan"}
        if not required.issubset(payload):
            raise ValueError("incomplete restoration payload")
        if not isinstance(payload["files"], dict):
            raise ValueError("restoration files must be a mapping")
        return {
            "adapter": "deterministic",
            "project_id": payload["project_id"],
            "snapshot_id": payload["snapshot_id"],
            "file_count": len(payload["files"]),
            "message_count": len(payload["conversation"]),
            "plan_revision": (payload["approved_plan"] or {}).get("revision"),
        }


@contextmanager
def runtime_session(user_id: str, dsn: str | None = None):
    dsn = dsn or get_settings().runtime_database_dsn
    if not dsn:
        raise ValueError("RUNTIME_DATABASE_DSN is not configured")
    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.user_id', %s, true)", (user_id,))
            conn.execute("SELECT set_config('app.is_platform_admin', %s, true)", ("false",))
            yield conn


def _safe_path(path: str) -> str:
    # Colon covers Windows drive prefixes; double slash covers UNC paths.
    if (not isinstance(path, str) or not path or "\\" in path or ":" in path
            or "\x00" in path or path.startswith("//")):
        raise ValueError(f"unsafe source path: {path!r}")
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"unsafe source path: {path!r}")
    pure = PurePosixPath(path)
    if pure.is_absolute() or pure.name.lower() in BLOCKED_NAMES:
        raise ValueError(f"unsafe source path: {path!r}")
    if any(part.lower() in BLOCKED_DIRS for part in pure.parts):
        raise ValueError(f"unsafe source path: {path!r}")
    return pure.as_posix()


def _validate_paths(paths) -> dict[str, str]:
    safe: dict[str, str] = {}
    validated: dict[str, str] = {}
    for original in paths:
        path = _safe_path(original)
        key = path.casefold()
        if any(key == old or key.startswith(old + "/") or old.startswith(key + "/")
               for old in safe):
            raise ValueError(f"conflicting source paths: {path!r}")
        safe[key] = path
        validated[original] = path
    return validated


def _validate_manifest(manifest) -> list[dict]:
    if not isinstance(manifest, list):
        raise ValueError("snapshot manifest must be a list")
    paths = _validate_paths(
        item.get("path") for item in manifest if isinstance(item, dict)
    )
    entries: list[dict] = []
    for item in manifest:
        original = item.get("path") if isinstance(item, dict) else None
        if not isinstance(original, str) or original not in paths:
            raise ValueError("invalid snapshot manifest entry")
        revision = item.get("revision")
        digest = item.get("sha256")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise ValueError("invalid snapshot manifest revision")
        if (not isinstance(digest, str) or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)):
            raise ValueError("invalid snapshot manifest hash")
        entries.append({"path": paths[original], "revision": revision, "sha256": digest})
    return entries


def _mime_type(path: str) -> str:
    return {
        ".js": "text/javascript",
        ".json": "application/json",
        ".py": "text/x-python",
        ".sql": "application/sql",
        ".vue": "text/plain",
        ".md": "text/markdown",
        ".html": "text/html",
    }.get(PurePosixPath(path).suffix.lower(), "text/plain")


def save_sources(user_id: str, project_id: str, files: dict[str, str], revision: int, dsn: str | None = None) -> int:
    if revision < 1:
        raise ValueError("revision must be positive")
    safe_by_original = _validate_paths(files)
    for original, content in files.items():
        if not isinstance(content, str):
            raise ValueError(f"source content must be text: {safe_by_original[original]}")
    saved = 0
    with runtime_session(user_id, dsn) as conn:
        for original in sorted(safe_by_original, key=lambda item: safe_by_original[item]):
            path = safe_by_original[original]
            content = files[original]
            row = conn.execute(
                "SELECT id FROM workspace.project_files WHERE project_id = %s AND file_path = %s",
                (project_id, path),
            ).fetchone()
            if row is None:
                file_id = conn.execute(
                    "INSERT INTO workspace.project_files "
                    "(project_id, file_path, content, mime_type) VALUES (%s, %s, %s, %s) RETURNING id",
                    (project_id, path, content, _mime_type(path)),
                ).fetchone()[0]
            else:
                file_id = row[0]
                conn.execute(
                    "UPDATE workspace.project_files SET content = %s, mime_type = %s, updated_at = now() "
                    "WHERE id = %s",
                    (content, _mime_type(path), file_id),
                )
            conn.execute(
                "INSERT INTO workspace.file_revisions "
                "(file_id, revision_number, content, created_by) VALUES (%s, %s, %s, %s)",
                (file_id, revision, content, user_id),
            )
            saved += 1
    return saved


def append_message(user_id: str, project_id: str, content: str, dsn: str | None = None) -> str:
    return _record_message(user_id, project_id, "user", content, dsn)


def _record_message(user_id: str, project_id: str, role: str, content: str, dsn: str | None = None) -> str:
    if role not in {"user", "assistant", "system"}:
        raise ValueError("invalid message role")
    if not content.strip():
        raise ValueError("message content required")
    with runtime_session(user_id, dsn) as conn:
        row = conn.execute(
            "INSERT INTO orchestration.project_messages (project_id, user_id, role, content) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (project_id, user_id, role, content),
        ).fetchone()
    return str(row[0])


def approve_plan(user_id: str, project_id: str, plan: dict, dsn: str | None = None) -> dict:
    if not isinstance(plan, dict) or not plan:
        raise ValueError("approved plan must be a non-empty object")
    with runtime_session(user_id, dsn) as conn:
        conn.execute("SELECT pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtext(%s))", (project_id,))
        revision = conn.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM orchestration.project_plans WHERE project_id = %s",
            (project_id,),
        ).fetchone()[0]
        row = conn.execute(
            "INSERT INTO orchestration.project_plans "
            "(project_id, revision, plan, approved_by, approved_at) "
            "VALUES (%s, %s, %s::jsonb, %s, %s) RETURNING id, approved_at",
            (project_id, revision, json.dumps(plan, ensure_ascii=False), user_id, datetime.now(timezone.utc)),
        ).fetchone()
    return {"id": str(row[0]), "revision": revision, "approved_at": row[1]}


def create_snapshot(user_id: str, project_id: str, label: str, dsn: str | None = None) -> dict:
    if not label.strip():
        raise ValueError("snapshot label required")
    with runtime_session(user_id, dsn) as conn:
        revision = conn.execute(
            "SELECT COALESCE(MAX(r.revision_number), 0) + 1 "
            "FROM workspace.file_revisions r JOIN workspace.project_files f ON f.id = r.file_id "
            "WHERE f.project_id = %s",
            (project_id,),
        ).fetchone()[0]
        manifest = _validate_manifest([
            {
                "path": row[0],
                "revision": row[1],
                "sha256": sha256(row[2].encode("utf-8")).hexdigest(),
            }
            for row in conn.execute(
                "SELECT f.file_path, r.revision_number, r.content "
                "FROM workspace.project_files f "
                "JOIN LATERAL (SELECT rr.revision_number, rr.content FROM workspace.file_revisions rr "
                "  WHERE rr.file_id = f.id AND rr.content IS NOT NULL "
                "  ORDER BY rr.revision_number DESC LIMIT 1) r ON true "
                "WHERE f.project_id = %s ORDER BY f.file_path",
                (project_id,),
            ).fetchall()
        ])
        row = conn.execute(
            "INSERT INTO workspace.project_snapshots "
            "(project_id, label, source_revision, manifest, created_by) "
            "VALUES (%s, %s, %s, %s::jsonb, %s) RETURNING id, created_at",
            (project_id, label, revision, json.dumps(manifest, ensure_ascii=False), user_id),
        ).fetchone()
    return {"id": str(row[0]), "source_revision": revision, "file_count": len(manifest), "created_at": row[1]}


def link_build(user_id: str, build_id: str, snapshot_id: str, dsn: str | None = None) -> None:
    with runtime_session(user_id, dsn) as conn:
        result = conn.execute(
            "UPDATE build.builds SET source_snapshot_id = %s "
            "WHERE id = %s AND (source_snapshot_id IS NULL OR source_snapshot_id = %s)",
            (snapshot_id, build_id, snapshot_id),
        )
        if result.rowcount != 1:
            raise LookupError("build not available for source mapping")


def load_project_state(user_id: str, project_id: str, dsn: str | None = None) -> dict:
    with runtime_session(user_id, dsn) as conn:
        project = conn.execute(
            "SELECT id, workspace_id, name, status FROM workspace.projects WHERE id = %s",
            (project_id,),
        ).fetchone()
        if project is None:
            raise LookupError("project not found")
        messages = [
            {"role": row[0], "content": row[1], "created_at": row[2]}
            for row in conn.execute(
                "SELECT role, content, created_at FROM orchestration.project_messages "
                "WHERE project_id = %s ORDER BY created_at, id",
                (project_id,),
            ).fetchall()
        ]
        plan = conn.execute(
            "SELECT id, revision, plan, approved_at FROM orchestration.project_plans "
            "WHERE project_id = %s ORDER BY revision DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        snapshot = conn.execute(
            "SELECT id, label, source_revision, manifest, created_at FROM workspace.project_snapshots "
            "WHERE project_id = %s ORDER BY created_at DESC, id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    return {
        "project": {"id": str(project[0]), "workspace_id": str(project[1]), "name": project[2], "status": project[3]},
        "conversation": messages,
        "approved_plan": None if plan is None else {
            "id": str(plan[0]), "revision": plan[1], "plan": plan[2], "approved_at": plan[3],
        },
        "snapshot": None if snapshot is None else {
            "id": str(snapshot[0]), "label": snapshot[1], "source_revision": snapshot[2],
            "manifest": snapshot[3], "created_at": snapshot[4],
        },
    }


def restore_project(
    user_id: str,
    project_id: str,
    adapter: AgentAdapter,
    snapshot_id: str | None = None,
    dsn: str | None = None,
) -> dict:
    state = load_project_state(user_id, project_id, dsn)
    if state["snapshot"] is None and snapshot_id is None:
        raise LookupError("no snapshot available for restoration")
    files: dict[str, str] = {}
    with runtime_session(user_id, dsn) as conn:
        if snapshot_id is None:
            snapshot = state["snapshot"]
        else:
            row = conn.execute(
                "SELECT id, label, source_revision, manifest, created_at "
                "FROM workspace.project_snapshots WHERE project_id = %s AND id = %s",
                (project_id, snapshot_id),
            ).fetchone()
            if row is None:
                raise LookupError("snapshot not found")
            snapshot = {
                "id": str(row[0]), "label": row[1], "source_revision": row[2],
                "manifest": row[3], "created_at": row[4],
            }
        for item in _validate_manifest(snapshot["manifest"]):
            content = conn.execute(
                "SELECT r.content FROM workspace.file_revisions r "
                "JOIN workspace.project_files f ON f.id = r.file_id "
                "WHERE f.project_id = %s AND f.file_path = %s "
                "AND r.revision_number = %s AND r.content IS NOT NULL",
                (project_id, item["path"], item["revision"]),
            ).fetchone()
            if content is None:
                raise LookupError(f"source revision missing: {item['path']}")
            if sha256(content[0].encode("utf-8")).hexdigest() != item["sha256"]:
                raise ValueError(f"snapshot integrity mismatch: {item['path']}")
            files[item["path"]] = content[0]
    payload = {
        "project_id": project_id,
        "snapshot_id": snapshot["id"],
        "source_revision": snapshot["source_revision"],
        "files": files,
        "conversation": state["conversation"],
        "approved_plan": state["approved_plan"],
    }
    return adapter.restore(payload)
