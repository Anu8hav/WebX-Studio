"""Redacted LangSmith-compatible trace recorder with live HTTP export.

Adheres to the official Site Studio observability & data-protection requirements:
- Correlates root run_id, project_id_hash, revision, node name, latency, model, repair count, build_id.
- Redacts prompts, source code, local filesystem paths, emails, API keys, and tokens.
- Exports strictly sanitized metadata spans to LangSmith REST API (`POST /runs`) via `httpx`
  whenever `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` is configured.
- Never crashes or blocks the orchestrator if LangSmith is disabled, misconfigured, or unreachable.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.settings import Settings

logger = logging.getLogger("site_studio_orchestrator.tracing")

_SECRET_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|lsv2_[0-9A-Za-z_-]{16,}|Bearer\s+[0-9A-Za-z._-]+|"
    r"(?:GEMINI_API_KEY|API_KEY|OLLAMA_API_KEY|HF_TOKEN|INTERNAL_SERVICE_TOKEN|LANGSMITH_API_KEY)\s*=\s*\S+)",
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


def _normalize_uuid(raw: str) -> str:
    try:
        return str(uuid.UUID(str(raw)))
    except (ValueError, TypeError, AttributeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"site-studio:{raw}"))


class RedactedTracer:
    """Records bounded sanitized trace spans locally and exports them to LangSmith when enabled."""

    def __init__(self, settings: Settings, max_events_per_run: int = 200) -> None:
        self.api_key = (settings.langsmith_api_key or "").strip()
        self.enabled = bool(settings.langsmith_tracing and self.api_key)
        self.project = (settings.langsmith_project or "site-studio-orchestrator").strip()
        self.endpoint = (
            getattr(settings, "langsmith_endpoint", "") or "https://api.smith.langchain.com"
        ).strip().rstrip("/")
        self.max_events_per_run = max_events_per_run
        self._spans: dict[str, list[dict[str, Any]]] = {}
        self._last_export_error: str = ""

    def _build_langsmith_payload(
        self,
        span: dict[str, Any],
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict[str, Any]:
        span_id = str(uuid.uuid4())
        trace_id = _normalize_uuid(span["run_id"])
        is_error = span["status"] in {"failed", "error"}
        return {
            "id": span_id,
            "trace_id": trace_id,
            "name": f"site_studio.{span['node']}",
            "run_type": "chain",
            "session_name": self.project,
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "inputs": {
                "run_id": span["run_id"],
                "project_id_hash": span["project_id_hash"],
                "revision": span["revision"],
                "node": span["node"],
                "model": span["model"],
                "repair_count": span["repair_count"],
                "redacted": True,
            },
            "outputs": {
                "status": span["status"],
                "duration_ms": span["duration_ms"],
                "build_id": span["build_id"],
                "error_category": span["error_category"],
            },
            "error": span["error_category"] if is_error else None,
            "extra": {
                "metadata": {
                    "service": "site-studio-agent-orchestrator",
                    "redacted": True,
                    "build_id": span["build_id"],
                    "repair_count": span["repair_count"],
                }
            },
            "tags": ["site-studio", str(span["node"]), str(span["status"])],
        }

    def _export_to_langsmith(self, payload: dict[str, Any]) -> bool:
        if not self.enabled or not self.endpoint.startswith(("https://", "http://")):
            return False
        url = f"{self.endpoint}/runs"
        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(
                timeout=5.0,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(url, json=payload, headers=headers)
            if response.status_code in {200, 201, 202}:
                self._last_export_error = ""
                return True
            self._last_export_error = f"http_{response.status_code}"
            logger.warning(
                "LangSmith export rejected span (status=%s, project=%s).",
                response.status_code,
                self.project,
            )
            return False
        except Exception as exc:
            self._last_export_error = type(exc).__name__
            logger.warning(
                "LangSmith export failed gracefully (%s); trace retained locally.",
                type(exc).__name__,
            )
            return False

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
        end_dt = datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(milliseconds=duration_ms)
        project_id_hash = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:16]
        span = {
            "timestamp": end_dt.isoformat(),
            "run_id": run_id,
            "project_id_hash": project_id_hash,
            "revision": redact_text(revision),
            "node": redact_text(node),
            "status": redact_text(status),
            "duration_ms": duration_ms,
            "model": redact_text(model),
            "build_id": redact_text(build_id),
            "repair_count": repair_count,
            "error_category": redact_text(error_category),
            "langsmith_exported": False,
        }
        if self.enabled:
            payload = self._build_langsmith_payload(span, start_dt, end_dt)
            span["langsmith_exported"] = self._export_to_langsmith(payload)

        bucket = self._spans.setdefault(run_id, [])
        if len(bucket) < self.max_events_per_run:
            bucket.append(span)
        logger.debug("trace_span %s", span)
        return span

    def get_run_traces(self, run_id: str) -> dict[str, Any]:
        spans = list(self._spans.get(run_id, []))
        exported_count = sum(1 for s in spans if s.get("langsmith_exported"))
        if not self.enabled:
            status = "local_sanitized_only"
        elif exported_count > 0:
            status = "active"
        elif self._last_export_error:
            status = f"export_failed_local_only ({self._last_export_error})"
        else:
            status = "configured"
        return {
            "run_id": run_id,
            "langsmith_enabled": self.enabled,
            "langsmith_project": self.project,
            "langsmith_endpoint": self.endpoint,
            "exported_count": exported_count,
            "tracing_status": status,
            "span_count": len(spans),
            "spans": spans,
        }
