from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def encode_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


class RunStore:
    """Thread-safe SQLite WAL store for run state, idempotency keys, and progress events."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(self.database_path, timeout=15)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    base_revision TEXT NOT NULL,
                    status TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS idempotency (
                    project_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    PRIMARY KEY (project_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS build_operations (
                    operation_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    source_hash TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    UNIQUE(run_id,source_hash,attempt)
                );
                CREATE TABLE IF NOT EXISTS commands (
                    command_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    base_revision TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    candidate_id TEXT,
                    source_hash TEXT,
                    sandbox_id TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    cleanup_status TEXT NOT NULL DEFAULT 'pending',
                    error_code TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS commands_run ON commands(run_id,created_at);
                CREATE TABLE IF NOT EXISTS events (
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    sequence INTEGER NOT NULL,
                    stage TEXT NOT NULL,
                    state TEXT NOT NULL,
                    message TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, sequence)
                );
                """
            )

    def create_run(
        self,
        run_id: str,
        project_id: str,
        base_revision: str,
        request: dict[str, Any],
        initial_state: dict[str, Any],
        idempotency_key: str,
    ) -> tuple[str, bool]:
        request_json = encode_json(request)
        request_hash = hashlib.sha256(request_json.encode("utf-8")).hexdigest()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT request_hash, run_id FROM idempotency "
                "WHERE project_id=? AND idempotency_key=?",
                (project_id, idempotency_key),
            ).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise ValueError("Idempotency key was already used with a different request")
                return str(existing["run_id"]), True

            now = utc_now()
            connection.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    project_id,
                    base_revision,
                    "queued",
                    request_json,
                    encode_json(initial_state),
                    now,
                    now,
                ),
            )
            connection.execute(
                "INSERT INTO idempotency VALUES (?, ?, ?, ?)",
                (project_id, idempotency_key, request_hash, run_id),
            )
            connection.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    1,
                    "supervisor",
                    "queued",
                    "Generation request accepted.",
                    now,
                    "{}",
                ),
            )
        return run_id, False

    def update_run(self, run_id: str, status: str, state: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE runs SET status=?, state_json=?, updated_at=? WHERE run_id=?",
                (status, encode_json(state), utc_now(), run_id),
            )

    def append_event(
        self,
        run_id: str,
        stage: str,
        state: str,
        message: str,
        metadata: dict[str, str | int | bool] | None = None,
    ) -> None:
        now = utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
                "FROM events WHERE run_id=?",
                (run_id,),
            ).fetchone()
            connection.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    row["next_sequence"],
                    stage,
                    state,
                    message[:500],
                    now,
                    encode_json(metadata or {}),
                ),
            )
            connection.execute(
                "UPDATE runs SET status=?, updated_at=? WHERE run_id=?",
                (state, now, run_id),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM runs WHERE run_id=?", (run_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row["run_id"],
            "project_id": row["project_id"],
            "base_revision": row["base_revision"],
            "status": row["status"],
            "request": json.loads(row["request_json"]),
            "state": json.loads(row["state_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = max(1, min(100, int(limit)))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT run_id, project_id, status, request_json, state_json, created_at, updated_at "
                "FROM runs ORDER BY created_at DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            state = json.loads(row["state_json"])
            request = json.loads(row["request_json"])
            plan = state.get("plan") or {}
            results.append(
                {
                    "run_id": row["run_id"],
                    "project_id": row["project_id"],
                    "status": row["status"],
                    "title": plan.get("title") or str(request.get("prompt", ""))[:48],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return results

    def get_events(self, run_id: str, after: int = 0, limit: int = -1) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM events WHERE run_id=? AND sequence>? ORDER BY sequence LIMIT ?",
                (run_id, after, limit),
            ).fetchall()
        return [
            {
                "run_id": row["run_id"],
                "sequence": row["sequence"],
                "stage": row["stage"],
                "state": row["state"],
                "message": row["message"],
                "timestamp": row["timestamp"],
                "metadata": json.loads(row["metadata_json"]),
            }
            for row in rows
        ]

    def recoverable_runs(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT run_id, state_json, status FROM runs "
                "WHERE status IN ('queued', 'planning', 'generating', 'verifying', "
                "'repairing', 'quality_review')"
            ).fetchall()
        return [
            {
                "run_id": row["run_id"],
                "state": json.loads(row["state_json"]),
                "status": row["status"],
            }
            for row in rows
        ]


    def build_operation(self, request, attempt):
        import uuid
        fingerprint = hashlib.sha256(encode_json(request.model_dump(mode="json")).encode()).hexdigest()
        scope = (request.run_id, request.source_hash, attempt)
        with self._connect() as conn:
            inserted = conn.execute("INSERT OR IGNORE INTO build_operations VALUES (?,?,?,?,?)",
                                    (str(uuid.uuid4()), *scope, fingerprint))
            row = conn.execute("SELECT operation_id,fingerprint FROM build_operations "
                               "WHERE run_id=? AND source_hash=? AND attempt=?", scope).fetchone()
            if row["fingerprint"] != fingerprint:
                raise ValueError("Build request changed")
            return row["operation_id"], bool(inserted.rowcount)

    def operation_ids(self, run_id):
        with self._connect() as conn:
            return [r[0] for r in conn.execute("SELECT operation_id FROM build_operations WHERE run_id=?", (run_id,))]

    def record_command(self, data):
        payload = data["payload"]
        with self._connect() as conn:
            conn.execute("INSERT INTO commands(command_id,run_id,project_id,base_revision,kind,candidate_id,"
                         "source_hash,created_at) VALUES (?,?,?,?,?,?,?,?)",
                         (data["command_id"],data["run_id"],data["project_id"],data["base_revision"],
                          data["kind"],payload.get("candidate_id"),payload.get("source_hash"),data["created_at"]))

    def command(self, command_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()
            return dict(row) if row else None

    def bind_preview(self, command_id, sandbox_id):
        if not isinstance(sandbox_id,str) or not sandbox_id:
            raise ValueError("Missing sandbox binding")
        with self._connect() as conn:
            conn.execute("UPDATE commands SET sandbox_id=? WHERE command_id=? AND kind='preview_start'",
                         (sandbox_id,command_id))

    def latest_preview(self, run_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM commands WHERE run_id=? AND kind IN "
                               "('preview_start','preview_stop','cancel') ORDER BY created_at DESC LIMIT 1",
                               (run_id,)).fetchone()
            return dict(row) if row else None

    def command_status(self, command_id, status, cleanup="complete", error=None):
        with self._connect() as conn:
            conn.execute("UPDATE commands SET status=?,cleanup_status=?,error_code=? WHERE command_id=?",
                         (status,cleanup,error,command_id))
