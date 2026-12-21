"""Persistent preview lifecycle over disposable Daytona sandboxes.

Adapted from the Daytona foundation (reference commit 9f281cb, app/preview.py)
to the Daytona SDK 2.x ``v0`` API.

Fixes the known unconditional PreviewManager initialization problem: the
Daytona client is created lazily on first use (in :meth:`start`), never in
``__init__``. Constructing a :class:`PreviewManager` -- and therefore starting
the FastAPI service -- needs no live Daytona credentials.

The preview sandbox is disposable and explicitly cleaned up: :meth:`stop`
deletes it, sessions carry a bounded TTL, and startup failures delete the
sandbox in a finally block so nothing leaks.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from daytona import Daytona
from daytona.v0 import SessionExecuteRequest

from app.policy import validate_sandbox_manifest
from app.sandbox import DaytonaSandbox

PREVIEW_PORT = 5173
BACKEND_PORT = 8000


@dataclass
class PreviewSession:
    sandbox: Any
    sandbox_id: str
    session_id: str
    port: int = PREVIEW_PORT
    expires_at: str = ""
    expires_at_epoch: float = 0.0


class PreviewManager:
    """Keep a Daytona sandbox alive so a running app can be previewed."""

    def __init__(self, ttl_seconds: int = 3600) -> None:
        # Lazy: no Daytona client here. The authenticated client is created on
        # first use inside :meth:`start`, so the service starts without
        # live Daytona credentials.
        self._client: Optional[Any] = None
        self._sessions: dict[str, PreviewSession] = {}
        self.ttl_seconds = ttl_seconds

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = Daytona()
        return self._client

    def start(
        self,
        run_id: str,
        files: list[dict[str, str]],
        sandbox_id: str | None = None,
    ) -> dict[str, Any]:
        """Create (or reattach to) a sandbox serving the candidate on port 5173.

        The preview uses a disposable SQLite preview database only
        (``DATABASE_URL=sqlite:///./site_studio_preview.db``). It is never the
        platform PostgreSQL DSN and never carries platform credentials.
        """

        existing = self._active_session(run_id)
        if existing is not None:
            return self.metadata(existing)

        if sandbox_id:
            try:
                sandbox = self.client.v0.get(sandbox_id)
                self._wait_for_port(sandbox, PREVIEW_PORT, attempts=1)
                self._wait_for_port(
                    sandbox,
                    BACKEND_PORT,
                    path="/healthz",
                    attempts=1,
                )
                session = PreviewSession(
                    sandbox=sandbox,
                    sandbox_id=sandbox_id,
                    session_id=f"site-studio-preview-{run_id[:8]}",
                    expires_at=self._expires_at(),
                    expires_at_epoch=self._expires_at_epoch(),
                )
                self._sessions[run_id] = session
                return self.metadata(session)
            except Exception:
                pass

        sandbox_manifest = next(
            (file["content"] for file in files if file["path"] == "sandbox.json"),
            None,
        )
        if sandbox_manifest is not None:
            validate_sandbox_manifest(sandbox_manifest)

        sandbox = self.client.v0.create()
        session_id = f"site-studio-preview-{uuid.uuid4().hex[:8]}"
        backend_session_id = f"{session_id}-api"
        try:
            runner = DaytonaSandbox()
            runner.sandbox = sandbox
            runner.upload_project(files)

            work_dir = sandbox.get_work_dir().rstrip("/")
            frontend = f"{work_dir}/site-studio/frontend"
            backend = f"{work_dir}/site-studio/backend"

            backend_install = runner.execute_result(
                "python -m pip install --disable-pip-version-check --no-input "
                "-r requirements.txt uvicorn",
                cwd=backend,
                timeout=180,
            )
            if not backend_install.passed:
                raise RuntimeError(f"Backend dependencies failed: {backend_install.output[-2000:]}")

            sandbox.process.create_session(backend_session_id)
            backend_started = sandbox.process.execute_session_command(
                backend_session_id,
                SessionExecuteRequest(
                    command=(
                        f"cd {backend} && DATABASE_URL=sqlite:///./site_studio_preview.db "
                        f"python -m uvicorn app.main:app --host 0.0.0.0 --port {BACKEND_PORT}"
                    ),
                    run_async=True,
                ),
            )
            try:
                self._wait_for_port(sandbox, BACKEND_PORT, path="/healthz")
            except RuntimeError as exc:
                logs = sandbox.process.get_session_command_logs(
                    backend_session_id, backend_started.cmd_id
                )
                raise RuntimeError(
                    f"{exc} stdout={logs.stdout} stderr={logs.stderr}"
                ) from exc

            install = runner.execute_result(
                "npm install --ignore-scripts --no-audit --no-fund",
                cwd=frontend,
                timeout=180,
            )
            if not install.passed:
                raise RuntimeError(f"npm install failed: {install.output[-2000:]}")

            sandbox.process.create_session(session_id)
            started = sandbox.process.execute_session_command(
                session_id,
                SessionExecuteRequest(
                    command=(
                        f"cd {frontend} && ./node_modules/.bin/vite "
                        f"--host 0.0.0.0 --port {PREVIEW_PORT}"
                    ),
                    run_async=True,
                ),
            )
            try:
                self._wait_for_port(sandbox, PREVIEW_PORT)
            except RuntimeError as exc:
                try:
                    logs = sandbox.process.get_session_command_logs(
                        session_id, started.cmd_id
                    )
                    raise RuntimeError(
                        f"{exc} stdout={logs.stdout} stderr={logs.stderr}"
                    ) from exc
                except Exception:
                    raise
        except Exception:
            try:
                self.client.v0.delete(sandbox)
            except Exception:
                pass
            raise

        session = PreviewSession(
            sandbox=sandbox,
            sandbox_id=sandbox.id,
            session_id=session_id,
            port=PREVIEW_PORT,
            expires_at=self._expires_at(),
            expires_at_epoch=self._expires_at_epoch(),
        )
        self._sessions[run_id] = session
        return self.metadata(session)

    def signed_url(self, run_id: str) -> str:
        session = self._active_session(run_id)
        if session is None:
            raise KeyError("No active preview for this run")
        preview = session.sandbox.create_signed_preview_url(
            session.port,
            expires_in_seconds=self.ttl_seconds,
        )
        return preview.url

    def stop(self, run_id: str) -> None:
        session = self._sessions.pop(run_id, None)
        if session is not None:
            try:
                self.client.v0.delete(session.sandbox)
            except Exception:
                pass

    def status(self, run_id: str) -> dict[str, Any]:
        session = self._active_session(run_id)
        if session is None:
            return {"status": "not_started"}
        return self.metadata(session)

    def _active_session(self, run_id: str) -> PreviewSession | None:
        session = self._sessions.get(run_id)
        if session is None:
            return None
        if session.expires_at_epoch and session.expires_at_epoch <= time.monotonic():
            self.stop(run_id)
            return None
        return session

    def metadata(self, session: PreviewSession) -> dict[str, Any]:
        return {
            "status": "running",
            "sandbox_id": session.sandbox_id,
            "port": session.port,
            "expires_at": session.expires_at,
        }

    def _expires_at(self) -> str:
        return (
            datetime.now(timezone.utc) + timedelta(seconds=self.ttl_seconds)
        ).isoformat()

    def _expires_at_epoch(self) -> float:
        return time.monotonic() + self.ttl_seconds

    def _wait_for_port(
        self,
        sandbox: Any,
        port: int,
        path: str = "/",
        attempts: int = 30,
    ) -> None:
        for attempt in range(attempts):
            result = sandbox.process.exec(
                f"curl -fsS http://127.0.0.1:{port}{path} >/dev/null",
                timeout=5,
            )
            if result.exit_code == 0:
                return
            if attempt + 1 < attempts:
                time.sleep(1)
        raise RuntimeError(f"Preview service did not respond on port {port}{path}")
