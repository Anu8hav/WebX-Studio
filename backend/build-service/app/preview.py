"""Launch the existing Vue/FastAPI preview and issue transient capabilities."""

from __future__ import annotations

import math
import re
import shlex
import time
from urllib.parse import urlsplit

from daytona.v0 import SessionExecuteRequest
from daytona.v0.common.errors import DaytonaNotFoundError

from app.policy import validate_dependency_manifest, validate_sandbox_manifest
from app.sandbox import PROJECT_ROOT, DaytonaSandbox, owned_sandbox

PREVIEW_PORT = 5173
BACKEND_PORT = 8000


class PreviewSandboxMissing(Exception):
    """Daytona confirmed that the recorded sandbox is gone."""


def validate_preview_manifests(files):
    manifests = {file["path"]: file["content"] for file in files}
    for path in ("frontend/package.json", "backend/requirements.txt"):
        validate_dependency_manifest(path, manifests[path])
    if "sandbox.json" in manifests:
        validate_sandbox_manifest(manifests["sandbox.json"])


def start_preview(runner: DaytonaSandbox, files, domain: str):
    runner.upload_project(files)
    backend = f"{PROJECT_ROOT}/backend"
    frontend = f"{PROJECT_ROOT}/frontend"
    if not runner.execute_result(
        "python -m pip install --disable-pip-version-check --no-input -r requirements.txt uvicorn",
        cwd=backend, timeout=180,
    ).passed:
        raise RuntimeError("Preview backend installation failed")
    if not runner.execute_result(
        "npm install --ignore-scripts --no-audit --no-fund", cwd=frontend, timeout=180,
    ).passed:
        raise RuntimeError("Preview frontend installation failed")

    process = runner.sandbox.process
    for session, cwd, command in (
        ("webx-preview-api", backend,
         f"DATABASE_URL=sqlite:///./site_studio_preview.db "
         f"python -m uvicorn app.main:app --host 127.0.0.1 --port {BACKEND_PORT}"),
        ("webx-preview-web", frontend,
         f"__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS=.{domain} ./node_modules/.bin/vite "
         f"--host 0.0.0.0 --port {PREVIEW_PORT} --strictPort"),
    ):
        process.create_session(session, request_timeout=runner.budget(10))
        process.execute_session_command(
            session, SessionExecuteRequest(command=f"cd {shlex.quote(cwd)} && {command}", run_async=True),
            timeout=runner.budget(10),
        )
    _wait_for_port(runner, BACKEND_PORT, "/health", "/healthz")
    _wait_for_port(runner, PREVIEW_PORT, "/")


def _wait_for_port(runner: DaytonaSandbox, port: int, *paths: str):
    for attempt in range(30):
        command = " || ".join(f"curl -fsS http://127.0.0.1:{port}{path} >/dev/null" for path in paths)
        if runner.execute_result(command, timeout=5).passed:
            return
        if attempt < 29:
            runner.budget(5)
            time.sleep(1)
    raise RuntimeError("Preview service did not become ready")


def running_preview_sandbox(row):
    try:
        _, sandbox = owned_sandbox(row, 3)
    except DaytonaNotFoundError:
        raise PreviewSandboxMissing from None
    if sandbox.public or sandbox.state != "started":
        raise RuntimeError("Preview sandbox is unavailable")
    return sandbox


def signed_preview_url(row, domain: str) -> str:
    sandbox = running_preview_sandbox(row)
    remaining = math.floor(row["expires_at"] - time.time())
    if remaining < 1:
        raise RuntimeError("Preview expired")
    preview = sandbox.create_signed_preview_url(
        PREVIEW_PORT, expires_in_seconds=min(60, remaining), request_timeout=3,
    )
    parsed = urlsplit(preview.url)
    expected = rf"{PREVIEW_PORT}-[a-z0-9-]+\.{re.escape(domain)}"
    if (
        parsed.scheme != "https" or not re.fullmatch(expected, parsed.netloc)
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment
        or any(ord(character) < 33 or character == "\\" for character in preview.url)
    ):
        raise RuntimeError("Preview origin is outside the configured Daytona domain")
    return preview.url
