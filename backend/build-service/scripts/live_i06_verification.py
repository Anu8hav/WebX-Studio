"""Live I06 Daytona verification (no mocks).

Runs the minimal Vue + FastAPI candidate used by the Build Service fixture set
through a running Build Service backed by Daytona.
Generated application code is executed only inside Daytona.

No secrets or signed URL tokens are printed.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from app.models import compute_source_hash
from app.settings import get_settings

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


def main() -> None:
    settings = get_settings()
    if not settings.api_key:
        raise RuntimeError("Set BUILD_SERVICE_INTERNAL_KEY before running the live check")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    base_url = os.environ.get("BUILD_SERVICE_URL", "http://127.0.0.1:8002")
    files = _files()
    source = {"project_id": "i06-live", "run_id": LIVE_RUN_ID,
              "source_hash": compute_source_hash(files), "files": files}
    headers = {"X-Internal-Service-Key": settings.api_key}

    with httpx.Client(base_url=base_url, headers=headers, trust_env=False,
                      timeout=settings.build_timeout_seconds + 30) as service:
        build = service.post("/builds", json={**source, "revision_id": "base"},
                             headers={"Idempotency-Key": str(uuid.uuid4())})
        if build.status_code != 200 or not build.json()["passed"]:
            raise RuntimeError("Live Build verification failed")

        try:
            start = service.post("/preview/start", json={**source, "candidate_id": "i06-candidate"},
                                 headers={"Idempotency-Key": str(uuid.uuid4())})
            if start.status_code != 200:
                raise RuntimeError("Live preview did not start")
            link = service.get("/preview/url", params={"run_id": LIVE_RUN_ID})
            if link.status_code != 200:
                raise RuntimeError("Live preview URL unavailable")
            # Keep the service key on the private client and suppress URL-bearing HTTP errors.
            try:
                with httpx.Client(timeout=30, trust_env=False) as browser:
                    page = browser.get(link.json()["preview_url"])
                if page.status_code != 200 or "I06 Live" not in page.text:
                    raise RuntimeError("Signed preview did not serve the expected page")
            except httpx.HTTPError:
                raise RuntimeError("Signed preview request failed") from None
        finally:
            stopped = service.post("/preview/stop", json={"run_id": LIVE_RUN_ID})
            if stopped.status_code != 200:
                raise RuntimeError("Live preview cleanup unconfirmed")
    print("live_daytona_result=passed", flush=True)


if __name__ == "__main__":
    main()
