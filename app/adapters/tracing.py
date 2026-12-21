"""Lightweight LangSmith-compatible redacted trace recorder.

Adheres to the official Site Studio observability & data-protection requirements:
- Correlates root run_id, project_id, revision, node name, latency, model, repair count, build_id.
- Redacts prompts, source code, local filesystem paths, emails, API keys, and tokens.
- Never crashes the orchestrator if the tracing endpoint is disabled or unreachable.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any

from app.settings import Settings

logger = logging.getLogger("site_studio_orchestrator.tracing")

_SECRET_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|Bearer\s+[0-9A-Za-z._-]+|"
    r"(?:GEMINI_API_KEY|API_KEY|OLLAMA_API_KEY|INTERNAL_SERVICE_TOKEN)\s*=\s*\S+)",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PATH_RE = re.compile(r"(?:/home/[^\s\"']+|/Users/[^\s\"']+|[A-Za-z]:\\[^\s\"']+)")


def redact_text(value: str) -> str:
    """Strip secrets, emails, and host-local paths before storing or exporting trace metadata."""
    cleaned = _SECRET_RE.sub("[REDACTED_SECRET]", value)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PATH_RE.sub("[REDACTED_PATH]", cleaned)
    return cleaned[:240]


class RedactedTracer:
    """Records bounded sanitized trace spans locally and optionally marks LangSmith export status."""

    def __init__(self, settings: Settings, max_events_per_run: int = 200) -> None:
        self.enabled = bool(settings.langsmith_tracing and settings.langsmith_api_key)
        self.project = settings.langsmith_project
        self.max_events_per_run = max_events_per_run
        self._spans: dict[str, list[dict[str, Any]]] = {}

    def record_span(
        self,
        *,
        run_id: str,
        project_id: str,
        node: str,
        status: str,
        started_monotonic: float,
        revision: str = "",
        model: str = "",
        build_id: str = "",
        repair_count: int = 0,
        error_category: str = "",
    ) -> dict[str, Any]:
        duration_ms = max(0, int((time.monotonic() - started_monotonic) * 1000))
        project_id_hash = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:16]
        span = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "project_id_hash": project_id_hash,
            "revision": revision,
            "node": node,
            "status": status,
            "duration_ms": duration_ms,
            "model": redact_text(model),
            "build_id": build_id,
            "repair_count": repair_count,
            "error_category": redact_text(error_category),
            "langsmith_exported": False,
        }
        bucket = self._spans.setdefault(run_id, [])
        if len(bucket) < self.max_events_per_run:
            bucket.append(span)
        logger.debug("trace_span %s", span)
        return span

    def get_run_traces(self, run_id: str) -> dict[str, Any]:
        spans = list(self._spans.get(run_id, []))
        return {
            "run_id": run_id,
            "langsmith_enabled": self.enabled,
            "langsmith_project": self.project,
            "tracing_status": "configured" if self.enabled else "local_sanitized_only",
            "span_count": len(spans),
            "spans": spans,
        }
