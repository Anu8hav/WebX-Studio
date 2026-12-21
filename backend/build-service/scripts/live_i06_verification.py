"""Live I06 Daytona verification (no mocks).

Runs the minimal Vue + FastAPI candidate used by the Build Service fixture set
through real Daytona sandbox operations and the existing PreviewManager.
Generated application code is executed only inside Daytona.

No secrets or signed URL tokens are printed.
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from daytona.v0 import SessionExecuteRequest

from app.models import compute_source_hash
from app.preview import PreviewManager
from app.sandbox import DaytonaSandbox
from app.validation import validate_source_files

PREVIEW_PORT = 5173
BACKEND_PORT = 8000
LIVE_RUN_ID = f"i06-live-{uuid.uuid4().hex[:8]}"


def _files() -> list[dict[str, str]]:
    sandbox_manifest = {
        "version": 1,
        "profile": "vue-fastapi-preview",
        "frontend_port": PREVIEW_PORT,
        "backend_port": BACKEND_PORT,
        "backend_module": "app.main:app",
        "database": "sqlite",
    }
    return [
        {
            "path": "sandbox.json",
            "content": json.dumps(sandbox_manifest, separators=(",", ":"), sort_keys=True),
        },
        {
            "path": "frontend/package.json",
            "content": json.dumps(
                {
                    "name": "i06-live-preview",
                    "private": True,
                    "version": "0.0.0",
                    "type": "module",
                    "scripts": {"build": "vite build"},
                    "dependencies": {"vue": "^3.5.0"},
                    "devDependencies": {
                        "vite": "^6.0.0",
                        "@vitejs/plugin-vue": "^5.2.0",
                    },
                },
                separators=(",", ":"),
                sort_keys=True,
            ),
        },
        {
            "path": "frontend/index.html",
            "content": (
                "<!doctype html><html><head><meta charset='UTF-8'>"
                "<meta name='viewport' content='width=device-width, initial-scale=1.0'>"
                "<title>I06 Live</title></head>"
                "<body><div id='app'></div>"
                "<script type='module' src='/src/main.js'></script></body></html>"
            ),
        },
        {
            "path": "frontend/vite.config.js",
            "content": (
                "import { defineConfig } from 'vite';\n"
                "import vue from '@vitejs/plugin-vue';\n"
                "export default defineConfig({ plugins: [vue()] });\n"
            ),
        },
        {
            "path": "frontend/src/main.js",
            "content": (
                "import { createApp } from 'vue';\n"
                "import App from './App.vue';\n"
                "createApp(App).mount('#app');\n"
            ),
        },
        {
            "path": "frontend/src/App.vue",
            "content": (
                "<template><main class='i06'><h1>I06 live verification</h1>"
                "<p>Vue + FastAPI sandbox is running.</p></main></template>\n"
                "<script>export default { name: 'I06LiveApp' };</script>\n"
                "<style>.i06{font-family:system-ui;padding:2rem}</style>\n"
            ),
        },
        {
            "path": "backend/requirements.txt",
            "content": "fastapi>=0.115\nuvicorn>=0.30\n",
        },
        {
            "path": "backend/app/main.py",
            "content": (
                "from fastapi import FastAPI\n\n"
                "app = FastAPI(title='I06 live verification')\n\n\n"
                "@app.get('/healthz')\n"
                "def healthz():\n"
                "    return {'status': 'ok', 'app': 'i06-live'}\n\n\n"
                "@app.get('/')\n"
                "def root():\n"
                "    return {'message': 'I06 live verification backend'}\n"
            ),
        },
        {
            "path": "backend/tests/test_health.py",
            "content": (
                "from fastapi.testclient import TestClient\n\n"
                "from app.main import app\n\n\n"
                "def test_healthz():\n"
                "    assert TestClient(app).get('/healthz').json()['status'] == 'ok'\n"
            ),
        },
    ]


def _elapsed(start: float) -> str:
    return f"{time.monotonic() - start:.1f}s"


def _mask(url: str) -> str:
    if "?" in url:
        return url.split("?", 1)[0] + "?<signed-token-redacted>"
    return url


def _terminal(value: object) -> str:
    """Make third-party command output safe for Windows cp1252 terminals."""

    return str(value).encode("ascii", "replace").decode("ascii")


def _wait_deleted(client, sandbox_id: str, timeout: float = 30.0) -> bool:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            client.v0.get(sandbox_id)
        except Exception:
            return True
        time.sleep(1)
    return False


def main() -> None:
    started = time.monotonic()
    files = _files()
    source_hash = compute_source_hash(files)
    validate_source_files(files, 200, 1_048_576, source_hash)
    print(f"run_id={LIVE_RUN_ID}", flush=True)
    print("source_policy=passed", flush=True)

    runner = DaytonaSandbox()
    manager = PreviewManager(ttl_seconds=600)
    sandbox_id: str | None = None
    stop_called = False
    cleanup_confirmed = False
    timed = time.monotonic()

    try:
        sandbox_id = runner.create()
        print(f"sandbox_created=true sandbox_id={sandbox_id} elapsed={_elapsed(timed)}", flush=True)
        timed = time.monotonic()

        uploaded = runner.upload_project(files)
        print(f"files_uploaded={uploaded} elapsed={_elapsed(timed)}", flush=True)
        timed = time.monotonic()

        work_dir = runner.sandbox.get_work_dir().rstrip("/")
        frontend = f"{work_dir}/site-studio/frontend"
        backend = f"{work_dir}/site-studio/backend"

        npm_install = runner.execute_result(
            "npm install --ignore-scripts --no-audit --no-fund",
            cwd=frontend,
            timeout=300,
        )
        print(
            "npm_install_exit="
            f"{npm_install.exit_code} elapsed={_elapsed(timed)}"
            f" tail={_terminal(npm_install.output.strip().splitlines()[-1:])}",
            flush=True,
        )
        if not npm_install.passed:
            raise RuntimeError(f"npm install failed: {npm_install.output[-2000:]}")
        timed = time.monotonic()

        frontend_build = runner.execute_result(
            "npm run build",
            cwd=frontend,
            timeout=180,
        )
        print(
            "frontend_build_exit="
            f"{frontend_build.exit_code} elapsed={_elapsed(timed)}"
            f" tail={_terminal(frontend_build.output.strip().splitlines()[-1:])}",
            flush=True,
        )
        if not frontend_build.passed:
            raise RuntimeError(f"frontend build failed: {frontend_build.output[-2000:]}")
        timed = time.monotonic()

        backend_install = runner.execute_result(
            "python -m pip install --disable-pip-version-check --no-input "
            "-r requirements.txt uvicorn",
            cwd=backend,
            timeout=300,
        )
        print(
            "backend_install_exit="
            f"{backend_install.exit_code} elapsed={_elapsed(timed)}"
            f" tail={_terminal(backend_install.output.strip().splitlines()[-1:])}",
            flush=True,
        )
        if not backend_install.passed:
            raise RuntimeError(f"backend install failed: {backend_install.output[-2000:]}")
        timed = time.monotonic()

        backend_session = f"{LIVE_RUN_ID}-api"
        runner.sandbox.process.create_session(backend_session)
        backend_started = runner.sandbox.process.execute_session_command(
            backend_session,
            SessionExecuteRequest(
                command=(
                    f"cd {backend} && DATABASE_URL=sqlite:///./site_studio_preview.db "
                    f"python -m uvicorn app.main:app --host 0.0.0.0 --port {BACKEND_PORT}"
                ),
                run_async=True,
            ),
        )
        manager._wait_for_port(runner.sandbox, BACKEND_PORT, path="/healthz", attempts=60)
        health = runner.sandbox.process.exec(
            f"curl -fsS http://127.0.0.1:{BACKEND_PORT}/healthz",
            timeout=10,
        )
        print(
            "backend_health_exit="
            f"{health.exit_code} elapsed={_elapsed(timed)}"
            f" body={health.result.strip()}",
            flush=True,
        )
        if health.exit_code != 0:
            logs = runner.sandbox.process.get_session_command_logs(
                backend_session, backend_started.cmd_id
            )
            raise RuntimeError(f"backend health failed: {logs.stderr}")
        timed = time.monotonic()

        frontend_session = f"{LIVE_RUN_ID}-web"
        runner.sandbox.process.create_session(frontend_session)
        runner.sandbox.process.execute_session_command(
            frontend_session,
            SessionExecuteRequest(
                command=(
                    f"cd {frontend} && ./node_modules/.bin/vite "
                    f"--host 0.0.0.0 --port {PREVIEW_PORT}"
                ),
                run_async=True,
            ),
        )
        manager._wait_for_port(runner.sandbox, PREVIEW_PORT, attempts=60)
        local_preview = runner.sandbox.process.exec(
            f"curl -fsS http://127.0.0.1:{PREVIEW_PORT}/",
            timeout=10,
        )
        print(
            "frontend_preview_exit="
            f"{local_preview.exit_code} elapsed={_elapsed(timed)}",
            flush=True,
        )
        if local_preview.exit_code != 0:
            raise RuntimeError("frontend preview did not respond inside sandbox")
        timed = time.monotonic()

        metadata = manager.start(LIVE_RUN_ID, files, sandbox_id=sandbox_id)
        if metadata["sandbox_id"] != sandbox_id:
            raise RuntimeError(
                f"PreviewManager did not reattach to created sandbox: {metadata['sandbox_id']}"
            )
        signed_url = manager.signed_url(LIVE_RUN_ID)
        print(
            f"signed_url_generated=true host={_mask(signed_url)} elapsed={_elapsed(timed)}",
            flush=True,
        )
        timed = time.monotonic()

        with httpx.Client(follow_redirects=True, timeout=30.0) as http:
            response = http.get(signed_url)
        body = response.text
        print(
            "signed_url_http_status="
            f"{response.status_code} elapsed={_elapsed(timed)}"
            f" has_expected_title={'I06 Live' in body}",
            flush=True,
        )
        if response.status_code != 200 or "I06 Live" not in body:
            raise RuntimeError(
                f"signed preview URL not accessible: status={response.status_code}"
                f" body={_terminal(body[:500])}"
            )
        timed = time.monotonic()

        manager.stop(LIVE_RUN_ID)
        stop_called = True
        runner.sandbox = None
        cleanup_confirmed = _wait_deleted(manager.client, sandbox_id)
        print(
            f"preview_stopped=true cleanup_confirmed={str(cleanup_confirmed).lower()}"
            f" elapsed={_elapsed(timed)}",
            flush=True,
        )
        timed = time.monotonic()

        if not cleanup_confirmed:
            raise RuntimeError(f"sandbox {sandbox_id} still present after preview stop")

        print(f"live_daytona_result=passed total_elapsed={_elapsed(started)}", flush=True)
    finally:
        if not cleanup_confirmed:
            if sandbox_id is not None and not stop_called and runner.sandbox is not None:
                sid = runner.sandbox.id
                runner.cleanup()
                if _wait_deleted(runner.client, sid):
                    cleanup_confirmed = True
            elif sandbox_id is not None and stop_called:
                cleanup_confirmed = _wait_deleted(manager.client, sandbox_id)
            print(
                f"cleanup_fallback_confirmed={str(cleanup_confirmed).lower()}"
                f" total_elapsed={_elapsed(started)}",
                flush=True,
            )


if __name__ == "__main__":
    main()
