"""Durable Build and preview state, owned by one service process."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException


def fingerprint(value: dict) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def utc_timestamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def build_operation(row: sqlite3.Row) -> dict:
    return {
        "operation_id": row["key"],
        "run_id": row["run_id"],
        "status": row["status"],
        "deadline_at": utc_timestamp(row["deadline"]),
        "result": json.loads(row["result"]) if row["result"] else None,
        "cleanup_status": row["cleanup_status"],
    }


class Operations:
    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "build-operations.sqlite3"

    @contextmanager
    def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Process death releases the lock. A second worker must never reconcile
        # or execute against state still owned by the first.
        with self.path.with_suffix(".lock").open("a+b") as lock:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt

                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise RuntimeError("Build state already has an active owner") from None
            else:
                import fcntl

                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise RuntimeError("Build state already has an active owner") from None
            self.query("""
                CREATE TABLE IF NOT EXISTS operations (
                    kind TEXT NOT NULL,
                    key TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    candidate_id TEXT,
                    source_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    deadline REAL NOT NULL,
                    expires_at REAL,
                    result TEXT,
                    sandbox_name TEXT,
                    sandbox_id TEXT,
                    cleanup_status TEXT NOT NULL DEFAULT 'pending',
                    retry_at REAL NOT NULL DEFAULT 0,
                    UNIQUE (kind, key)
                )
            """)
            self.query("CREATE INDEX IF NOT EXISTS operation_runs ON operations(kind, run_id)")
            self.query("CREATE INDEX IF NOT EXISTS operation_cleanup ON operations(cleanup_status, retry_at)")
            yield

    def query(self, sql: str, *params):
        with closing(sqlite3.connect(self.path, timeout=1, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            cursor = db.execute(sql, params)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def get(self, kind: str, key: str):
        rows = self.query("SELECT * FROM operations WHERE kind=? AND key=?", kind, key)
        return rows[0] if rows else None

    def accept(self, kind: str, key: str, payload: dict, deadline: float):
        digest = fingerprint(payload)
        created = self.query("""
            INSERT INTO operations (kind, key, fingerprint, run_id, project_id,
                candidate_id, source_hash, status, deadline)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kind,key) DO NOTHING
        """, kind, key, digest, payload["run_id"], payload["project_id"], payload.get("candidate_id"),
            payload["source_hash"], "queued" if kind == "build" else "starting", deadline)
        row = self.get(kind, key)
        if row["fingerprint"] != digest:
            raise HTTPException(409, "Idempotency key already used for a different request")
        return row, bool(created)

    def previews(self, run_id: str):
        return self.query("SELECT * FROM operations WHERE kind='preview' AND run_id=? ORDER BY rowid DESC", run_id)

    def reserve_sandbox(self, kind: str, key: str, name: str) -> bool:
        return bool(self.query("""
            UPDATE operations SET sandbox_name=?
            WHERE kind=? AND key=? AND sandbox_name IS NULL
                AND status IN ('running', 'starting') AND deadline>?
        """, name, kind, key, time.time()))

    def remember_sandbox(self, kind: str, key: str, sandbox_id: str):
        self.query("UPDATE operations SET sandbox_id=? WHERE kind=? AND key=?", sandbox_id, kind, key)

    def finish(self, kind: str, key: str, status: str, result: dict | None = None, expires_at: float | None = None):
        # Checking the deadline in the same write as the result fences late
        # completions, even if the event loop has not served its timer yet.
        self.query("""
            WITH clock(now) AS (SELECT (julianday('now') - 2440587.5) * 86400.0)
            UPDATE operations SET
                status=CASE WHEN deadline<=(SELECT now FROM clock) AND ?!='stopping' THEN
                    CASE kind WHEN 'build' THEN 'timed_out' ELSE 'failed' END ELSE ? END,
                result=CASE WHEN deadline>(SELECT now FROM clock) THEN ? END,
                expires_at=CASE WHEN deadline>(SELECT now FROM clock) THEN ? END,
                cleanup_status=CASE WHEN sandbox_name IS NULL THEN 'complete' ELSE cleanup_status END
            WHERE kind=? AND key=? AND (
                (kind='build' AND status IN ('queued','running'))
                OR (kind='preview' AND status='starting'))
        """, status, status, json.dumps(result) if result is not None else None, expires_at, kind, key)
        return self.get(kind, key)

    def reconcile(self):
        for row in self.query("SELECT * FROM operations WHERE (kind='build' AND status IN ('queued','running')) OR status='starting'"):
            self.finish(row["kind"], row["key"], "failed")
        self.query("""
            UPDATE operations AS previous SET status='stopping'
            WHERE previous.kind='preview' AND previous.status='running' AND EXISTS (
                SELECT 1 FROM operations AS newer WHERE newer.kind='preview'
                AND newer.run_id=previous.run_id AND newer.rowid>previous.rowid
            )
        """)

    def expire_previews(self):
        self.query("UPDATE operations SET status='expired' WHERE kind='preview' AND status='running' AND expires_at<=?", time.time())
