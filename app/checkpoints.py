"""Per-batch disk checkpoint store for resumable multi-agent code generation."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BatchCheckpointStore:
    """Persists per-batch Codegen responses and accumulated files under ./checkpoints/<run_id>.json."""

    def __init__(self, checkpoints_dir: Path) -> None:
        self.checkpoints_dir = checkpoints_dir.resolve()
        self.checkpoints_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, run_id: str) -> Path:
        safe_id = "".join(ch for ch in run_id if ch.isalnum() or ch in {"-", "_"}) or "run"
        return self.checkpoints_dir / f"{safe_id}.json"

    def load(self, run_id: str) -> dict[str, Any] | None:
        target = self.path_for(run_id)
        if not target.is_file():
            return None
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def save(self, run_id: str, payload: dict[str, Any]) -> Path:
        """Write checkpoint atomically so mid-write interruption never corrupts progress."""
        target = self.path_for(run_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        record = {
            **payload,
            "run_id": run_id,
            "updated_at": _utc_now(),
        }
        serialized = json.dumps(record, indent=2, ensure_ascii=True, default=str)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target.stem}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        return target

    def initialize_if_missing(
        self,
        run_id: str,
        prompt: str,
        compliance_profile: dict[str, Any],
        plan: dict[str, Any],
        batches: list[dict[str, Any]],
    ) -> dict[str, Any]:
        existing = self.load(run_id)
        if existing and existing.get("batches"):
            return existing
        payload = {
            "run_id": run_id,
            "prompt": prompt,
            "compliance_profile": compliance_profile,
            "plan_title": plan.get("title", ""),
            "batches": batches,
            "completed_batches": [],
            "batch_responses": {},
            "files": {},
            "status": "in_progress",
            "last_error": None,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        self.save(run_id, payload)
        return payload

    def record_batch(
        self,
        run_id: str,
        batch_id: str,
        batch_files: list[dict[str, str]],
        meta: dict[str, Any],
    ) -> dict[str, Any]:
        data = self.load(run_id) or {
            "run_id": run_id,
            "completed_batches": [],
            "batch_responses": {},
            "files": {},
            "status": "in_progress",
            "created_at": _utc_now(),
        }
        files_map: dict[str, str] = dict(data.get("files") or {})
        for entry in batch_files:
            files_map[entry["path"]] = entry["content"]
        completed: list[str] = list(data.get("completed_batches") or [])
        if batch_id not in completed:
            completed.append(batch_id)
        responses: dict[str, Any] = dict(data.get("batch_responses") or {})
        responses[batch_id] = {
            "batch_id": batch_id,
            "provider": meta.get("provider", "unknown"),
            "model": meta.get("model", "unknown"),
            "summary": meta.get("summary", ""),
            "file_paths": [entry["path"] for entry in batch_files],
            "file_count": len(batch_files),
            "total_bytes": sum(len(entry["content"].encode("utf-8")) for entry in batch_files),
            "saved_at": _utc_now(),
        }
        data["files"] = files_map
        data["completed_batches"] = completed
        data["batch_responses"] = responses
        data["last_error"] = None
        data["status"] = "in_progress"
        self.save(run_id, data)
        return data

    def mark_status(
        self,
        run_id: str,
        status: str,
        error: str | None = None,
    ) -> None:
        data = self.load(run_id)
        if not data:
            return
        data["status"] = status
        data["last_error"] = error
        self.save(run_id, data)

    def delete(self, run_id: str) -> None:
        target = self.path_for(run_id)
        if target.exists():
            try:
                target.unlink()
            except OSError:
                pass
