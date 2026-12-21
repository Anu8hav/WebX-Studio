"""Local no-Docker live preview runner using SQLAlchemy + httpx reverse proxy.

Design & Safety Notes:
- Designed for trusted LOCAL development/demo use without requiring Docker.
- Runs the generated FastAPI backend inside an isolated per-run subfolder under
  `state/previews/<run_id>/` using a minimal scrubbed environment (host secrets
  such as GEMINI_API_KEY, API_KEY, and INTERNAL_SERVICE_TOKEN are never passed).
- Uses SQLAlchemy with either:
  * Per-run SQLite file (`sqlite:///<run_dir>/data/app.db`) when PREVIEW_DATABASE_URL is unset, OR
  * Your configured PostgreSQL URL (`PREVIEW_DATABASE_URL=postgresql+psycopg://...`).
- Uses `httpx` to health-probe the running generated backend and proxy API calls
  through same-origin `/v1/runs/{run_id}/preview/api/...` with zero CORS friction.
- For untrusted multi-user production hosting, disable host execution
  (`ENABLE_LOCAL_PREVIEW_RUNNER=false`) and use Docker/Daytona sandboxing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from app.policy import validate_patch_path

logger = logging.getLogger("site_studio_orchestrator.preview")

_SAFE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ALLOWED_PROXY_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
_SCRUBBED_ENV_KEYS = (
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "TMP",
    "TEMP",
    "HOME",
    "USERPROFILE",
    "LANG",
    "LC_ALL",
    "PYTHONIOENCODING",
)
_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",
}


class PreviewRuntimeError(RuntimeError):
    """Raised when a local preview backend cannot be started, reached, or safely resolved."""


def _validate_run_id(run_id: str) -> str:
    cleaned = str(run_id or "").strip()
    if not _SAFE_RUN_ID_RE.match(cleaned):
        raise PreviewRuntimeError("Invalid run_id format for preview runner.")
    return cleaned


def _validate_proxy_path(sub_path: str) -> str:
    decoded = unquote(sub_path or "")
    for candidate in (sub_path or "", decoded):
        if "\\" in candidate or "\x00" in candidate or "://" in candidate:
            raise PreviewRuntimeError("Invalid API proxy path.")
        if any(part == ".." for part in candidate.lstrip("/").split("/")):
            raise PreviewRuntimeError("Path traversal is not allowed in API proxy path.")
    return (sub_path or "").lstrip("/")


def _pick_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _redact_db_target(database_url: str) -> str:
    """Return a safe display label for the database without leaking credentials."""
    if database_url.lower().startswith("sqlite"):
        return "local-sqlite (app.db)"
    try:
        parts = urlsplit(database_url)
        host = parts.hostname or "unknown-host"
        port = f":{parts.port}" if parts.port else ""
        dbname = parts.path.lstrip("/") or "db"
        return f"{parts.scheme.split('+')[0]}://{host}{port}/{dbname}"
    except Exception:
        return "configured-database"


def _database_mode(database_url: str) -> str:
    lower = database_url.lower()
    if lower.startswith("sqlite"):
        return "sqlite"
    if "postgres" in lower:
        return "postgresql"
    return "sqlalchemy"


def _read_log_tail(log_path: Path, max_chars: int = 1200) -> str:
    try:
        if not log_path.is_file():
            return ""
        text = log_path.read_text(encoding="utf-8", errors="replace")
        return text[-max_chars:].strip()
    except OSError:
        return ""


@dataclass
class PreviewSession:
    run_id: str
    port: int
    run_dir: Path
    backend_dir: Path
    log_path: Path
    database_mode: str
    database_target: str
    process: subprocess.Popen[bytes]
    log_file: Any = None
    started_at: float = field(default_factory=time.time)
    seeded: bool = False

    def is_alive(self) -> bool:
        return self.process.poll() is None

    def to_status_dict(self, health_status: str = "unknown") -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": "running" if self.is_alive() else "stopped",
            "port": self.port,
            "backend_url": f"http://127.0.0.1:{self.port}",
            "preview_url": f"/v1/runs/{self.run_id}/preview",
            "proxy_api_base": f"/v1/runs/{self.run_id}/preview/api",
            "database_mode": self.database_mode,
            "database_target": self.database_target,
            "health_status": health_status,
            "seeded": self.seeded,
            "uptime_seconds": round(max(0.0, time.time() - self.started_at), 1),
        }


class LocalPreviewManager:
    """Manages per-run local FastAPI + SQLAlchemy preview backends proxied via httpx."""

    def __init__(
        self,
        previews_root: Path,
        enabled: bool = True,
        database_url_override: str = "",
        startup_timeout_seconds: float = 45.0,
    ) -> None:
        self.previews_root = previews_root.resolve()
        self.enabled = bool(enabled)
        self.database_url_override = database_url_override.strip()
        self.startup_timeout_seconds = max(3.0, float(startup_timeout_seconds))
        self._sessions: dict[str, PreviewSession] = {}

    def _resolve_run_dir(self, run_id: str) -> Path:
        safe_id = _validate_run_id(run_id)
        self.previews_root.mkdir(parents=True, exist_ok=True)
        run_dir = (self.previews_root / safe_id).resolve()
        if not run_dir.is_relative_to(self.previews_root):
            raise PreviewRuntimeError("Preview directory escaped sandbox root.")
        return run_dir

    def _write_candidate_files(self, run_dir: Path, files: list[dict[str, Any]]) -> None:
        for item in files:
            rel_path = validate_patch_path(str(item.get("path", "")))
            target = (run_dir / rel_path).resolve()
            if not target.is_relative_to(run_dir):
                raise PreviewRuntimeError(f"Refused to write outside preview dir: {rel_path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(item.get("content", "")), encoding="utf-8")

    def _build_child_env(self, backend_dir: Path, database_url: str) -> dict[str, str]:
        env: dict[str, str] = {}
        for key in _SCRUBBED_ENV_KEYS:
            value = os.environ.get(key)
            if value is not None:
                env[key] = value
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONPATH"] = str(backend_dir)
        env["DATABASE_URL"] = database_url
        return env

    def _maybe_run_seed(self, backend_dir: Path, env: dict[str, str], log_path: Path) -> bool:
        seed_script = backend_dir / "seed.py"
        if not seed_script.is_file():
            return False
        try:
            proc = subprocess.run(
                [sys.executable, str(seed_script)],
                cwd=str(backend_dir),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=15,
                check=False,
                shell=False,
            )
            if proc.stdout:
                with log_path.open("a", encoding="utf-8", errors="replace") as log_f:
                    log_f.write("\n--- seed.py output ---\n")
                    log_f.write(proc.stdout.decode("utf-8", errors="replace"))
            return proc.returncode == 0
        except Exception as exc:
            logger.warning("Preview seed.py did not complete cleanly: %s", type(exc).__name__)
            return False

    async def start_preview(
        self,
        run_id: str,
        files: list[dict[str, Any]],
        run_seed: bool = True,
    ) -> dict[str, Any]:
        safe_id = _validate_run_id(run_id)
        if not self.enabled:
            raise PreviewRuntimeError(
                "Local preview runner is disabled (set ENABLE_LOCAL_PREVIEW_RUNNER=true for trusted local testing)."
            )
        if not files:
            raise PreviewRuntimeError("No generated files are available for this run yet.")

        await self.stop_preview(safe_id)

        run_dir = self._resolve_run_dir(safe_id)
        self._write_candidate_files(run_dir, files)

        backend_dir = (run_dir / "backend").resolve()
        if not (backend_dir / "app" / "main.py").is_file():
            raise PreviewRuntimeError(
                "Generated project is missing backend/app/main.py; cannot start live preview backend."
            )

        data_dir = (run_dir / "data").resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
        sqlite_path = data_dir / "app.db"
        is_fresh_db = not sqlite_path.exists()

        if self.database_url_override:
            database_url = self.database_url_override
        else:
            # SQLAlchemy SQLite URL using forward slashes for cross-platform safety
            database_url = f"sqlite:///{sqlite_path.as_posix()}"

        env = self._build_child_env(backend_dir, database_url)
        log_path = run_dir / "preview.log"
        port = _pick_free_loopback_port()

        log_file = log_path.open("wb")
        popen_kwargs: dict[str, Any] = {
            "cwd": str(backend_dir),
            "env": env,
            "stdin": subprocess.DEVNULL,
            "stdout": log_file,
            "stderr": subprocess.STDOUT,
            "shell": False,
        }
        if sys.platform == "win32" and hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                **popen_kwargs,
            )
        except Exception as exc:
            log_file.close()
            raise PreviewRuntimeError(
                f"Failed to launch generated FastAPI backend ({type(exc).__name__})."
            ) from exc

        session = PreviewSession(
            run_id=safe_id,
            port=port,
            run_dir=run_dir,
            backend_dir=backend_dir,
            log_path=log_path,
            database_mode=_database_mode(database_url),
            database_target=_redact_db_target(database_url),
            process=process,
            log_file=log_file,
            seeded=False,
        )
        self._sessions[safe_id] = session

        healthy = await self._wait_for_health(session)
        if not healthy:
            tail = _read_log_tail(log_path)
            still_running = session.is_alive()
            await self.stop_preview(safe_id)
            detail = f"\nLogs:\n{tail}" if tail else ""
            hint = (
                " The backend process was still starting up/importing modules — "
                "increase PREVIEW_STARTUP_TIMEOUT_SECONDS in .env if your machine is slow on cold starts."
                if still_running
                else ""
            )
            if not still_running and tail:
                if "NameError" in tail or "ModuleNotFoundError" in tail or "ImportError" in tail:
                    hint = (
                        " Note: This is a generated Python code bug (missing import or undefined symbol), "
                        "NOT a database connection error. You can still view the working UI directly at "
                        f"GET /v1/runs/{safe_id}/preview (no backend DB needed for self-contained previews)."
                    )
            raise PreviewRuntimeError(
                f"Generated backend did not pass GET /healthz within {self.startup_timeout_seconds:g}s.{hint}{detail}"
            )

        if run_seed and (is_fresh_db or bool(self.database_url_override)):
            session.seeded = await asyncio.to_thread(
                self._maybe_run_seed, backend_dir, env, log_path
            )

        return session.to_status_dict(health_status="ok")

    async def _wait_for_health(self, session: PreviewSession) -> bool:
        deadline = time.monotonic() + self.startup_timeout_seconds
        url = f"http://127.0.0.1:{session.port}/healthz"
        async with httpx.AsyncClient(
            timeout=2.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            while time.monotonic() < deadline:
                if not session.is_alive():
                    return False
                try:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        return True
                except httpx.RequestError:
                    pass
                await asyncio.sleep(0.35)
        return False

    async def get_status(self, run_id: str) -> dict[str, Any]:
        safe_id = _validate_run_id(run_id)
        session = self._sessions.get(safe_id)
        if session is None or not session.is_alive():
            if session is not None:
                await self.stop_preview(safe_id)
            return {
                "run_id": safe_id,
                "status": "stopped",
                "enabled": self.enabled,
                "preview_url": f"/v1/runs/{safe_id}/preview",
                "proxy_api_base": f"/v1/runs/{safe_id}/preview/api",
                "database_mode": _database_mode(self.database_url_override or "sqlite:///"),
                "health_status": "stopped",
            }
        health = "ok"
        try:
            async with httpx.AsyncClient(
                timeout=2.0, follow_redirects=False, trust_env=False
            ) as client:
                resp = await client.get(f"http://127.0.0.1:{session.port}/healthz")
                health = "ok" if resp.status_code == 200 else f"http_{resp.status_code}"
        except httpx.RequestError:
            health = "unreachable"
        payload = session.to_status_dict(health_status=health)
        payload["enabled"] = self.enabled
        return payload

    async def proxy_api(
        self,
        run_id: str,
        method: str,
        sub_path: str,
        query_string: str = "",
        body: bytes = b"",
        content_type: str | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        """Forward same-origin preview API requests to the run's loopback FastAPI backend via httpx."""
        safe_id = _validate_run_id(run_id)
        session = self._sessions.get(safe_id)
        if session is None or not session.is_alive():
            raise PreviewRuntimeError(
                "Live preview backend is not running for this run. Call POST /v1/runs/{run_id}/preview/start first."
            )
        method_upper = method.upper()
        if method_upper not in _ALLOWED_PROXY_METHODS:
            raise PreviewRuntimeError(f"Unsupported HTTP method for preview proxy: {method_upper}")
        cleaned = _validate_proxy_path(sub_path)
        target_path = "/healthz" if cleaned == "healthz" else f"/api/{cleaned}"
        # SSRF guard: strictly connects only to the allocated loopback port for this run_id
        url = f"http://127.0.0.1:{session.port}{target_path}"
        if query_string:
            url = f"{url}?{query_string}"

        headers: dict[str, str] = {"Accept": "application/json"}
        if content_type:
            headers["Content-Type"] = content_type

        try:
            async with httpx.AsyncClient(
                timeout=15.0,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                upstream = await client.request(
                    method_upper,
                    url,
                    content=body if body else None,
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            raise PreviewRuntimeError("Preview backend timed out handling the request.") from exc
        except httpx.RequestError as exc:
            raise PreviewRuntimeError(
                f"Preview backend unreachable ({type(exc).__name__})."
            ) from exc

        safe_headers = {
            k: v
            for k, v in upstream.headers.items()
            if k.lower() not in _HOP_BY_HOP_HEADERS
        }
        return upstream.status_code, upstream.content, safe_headers

    async def stop_preview(self, run_id: str) -> dict[str, Any]:
        safe_id = _validate_run_id(run_id)
        session = self._sessions.pop(safe_id, None)
        if session is not None:
            try:
                if session.is_alive():
                    session.process.terminate()
                    try:
                        await asyncio.to_thread(session.process.wait, 3.0)
                    except subprocess.TimeoutExpired:
                        session.process.kill()
                        await asyncio.to_thread(session.process.wait, 2.0)
            finally:
                if session.log_file is not None:
                    try:
                        session.log_file.close()
                    except Exception:
                        pass
        return {"run_id": safe_id, "status": "stopped"}

    async def stop_all(self) -> None:
        for run_id in list(self._sessions.keys()):
            await self.stop_preview(run_id)

    def render_live_preview_html(
        self,
        run_id: str,
        files: list[dict[str, Any]],
    ) -> str:
        """Serve the candidate's frontend/preview.html with a safe same-origin httpx API bridge banner."""
        safe_id = _validate_run_id(run_id)
        preview_content = next(
            (str(f.get("content", "")) for f in files if f.get("path") == "frontend/preview.html"),
            "",
        )
        if not preview_content:
            raise PreviewRuntimeError(
                "This run does not include frontend/preview.html yet."
            )

        session = self._sessions.get(safe_id)
        running = bool(session is not None and session.is_alive())
        meta = {
            "runId": safe_id,
            "running": running,
            "apiBase": f"/v1/runs/{safe_id}/preview/api",
            "databaseMode": session.database_mode if session else _database_mode(self.database_url_override or "sqlite:///"),
            "databaseTarget": session.database_target if session else "not-started",
        }
        meta_json = json.dumps(meta).replace("<", "\\u003c")
        bridge_script = (
            "<script>"
            f"window.__SITE_STUDIO_PREVIEW__ = {meta_json};"
            "(function(){"
            "var info = window.__SITE_STUDIO_PREVIEW__;"
            "var bar = document.createElement('div');"
            "bar.setAttribute('role','status');"
            "bar.setAttribute('aria-live','polite');"
            "bar.style.cssText='position:fixed;bottom:12px;right:12px;z-index:99999;padding:8px 12px;"
            "border-radius:999px;font:600 12px/1.2 system-ui,sans-serif;box-shadow:0 6px 20px rgba(15,23,42,.22);"
            "border:1px solid rgba(148,163,184,.4);color:#f8fafc;background:'+(info.running?'#065f46':'#334155')+';';"
            "bar.textContent = info.running"
            " ? ('Live DB Active (' + info.databaseMode + ') · httpx proxy ready')"
            " : 'Static preview (call POST /preview/start to connect SQLAlchemy DB)';"
            "if(document.body){document.body.appendChild(bar);}"
            "})();"
            "</script>"
        )
        if re.search(r"</body\s*>", preview_content, re.IGNORECASE):
            return re.sub(
                r"</body\s*>",
                bridge_script + "</body>",
                preview_content,
                count=1,
                flags=re.IGNORECASE,
            )
        return preview_content + bridge_script
