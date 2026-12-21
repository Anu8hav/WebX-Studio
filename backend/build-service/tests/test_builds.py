"""Build endpoint tests with mocked Daytona verification."""

from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from app.main import create_app
from app.preview import PreviewManager


class FakePreviewManager:
    def __init__(self) -> None:
        self.started = []
        self.stopped = []

    def start(self, run_id, files, sandbox_id=None):
        self.started.append((run_id, files, sandbox_id))
        return {"status": "running", "sandbox_id": "sbx-1", "port": 5173, "expires_at": "later"}

    def status(self, run_id):
        return {"status": "running", "sandbox_id": "sbx-1", "port": 5173, "expires_at": "later"}

    def signed_url(self, run_id):
        return "https://preview.example.test/signed"

    def stop(self, run_id):
        self.stopped.append(run_id)


def _app():
    return create_app(preview_manager=FakePreviewManager())


def _headers():
    return {"X-Internal-Service-Key": "test-build-key-123"}


def _source_hash(files):
    canonical = [
        {
            "path": f["path"],
            "content_hash": hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
        }
        for f in sorted(files, key=lambda x: x["path"])
    ]
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class TestBuilds:
    def test_builds_success(self, monkeypatch):
        import app.main as main_module

        monkeypatch.setattr(
            main_module,
            "verify_frontend_build",
            lambda files: {
                "profile": "daytona_frontend_build",
                "passed": True,
                "failure_category": None,
                "checks": [
                    {"name": "runtime_policy", "passed": True, "detail": "ok"},
                    {"name": "npm_install", "passed": True, "detail": "ok"},
                    {"name": "frontend_build", "passed": True, "detail": "ok"},
                    {"name": "python_dependencies", "passed": True, "detail": "ok"},
                    {"name": "backend_import", "passed": True, "detail": "ok"},
                    {"name": "backend_tests", "passed": True, "detail": "ok"},
                ],
            },
        )
        files = [
            {"path": "frontend/src/App.vue", "content": "<template><main>ok</main></template>"},
            {"path": "frontend/package.json", "content": '{"scripts":{"build":"vite build"},"dependencies":{"vue":"^3.5.0"},"devDependencies":{"vite":"^6.0.0","@vitejs/plugin-vue":"^5.2.0"}}'},
            {"path": "backend/requirements.txt", "content": "fastapi==0.168.3\n"},
        ]
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": _source_hash(files),
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["provider"] == "daytona"
        assert body["passed"] is True
        assert body["profile"] == "daytona_frontend_build"
        assert body["runtime_build"] == "passed"
        assert body["build_id"].startswith("daytona-")

    def test_builds_classified_failure(self, monkeypatch):
        import app.main as main_module

        monkeypatch.setattr(
            main_module,
            "verify_frontend_build",
            lambda files: {
                "profile": "daytona_frontend_build",
                "passed": False,
                "failure_category": "build_failure",
                "checks": [
                    {"name": "runtime_policy", "passed": True, "detail": "ok"},
                    {"name": "frontend_build", "passed": False, "detail": "src/App.vue:1:1 error"},
                ],
            },
        )
        files = [{"path": "frontend/src/App.vue", "content": "<template><main>{{ broken }}</main></template>"}]
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": _source_hash(files),
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["passed"] is False
        assert body["warning"] == "build_failure"
        assert body["runtime_build"] == "failed"
        assert any("frontend_build" in d["message"] for d in body["diagnostics"])

    def test_builds_infrastructure_failure(self, monkeypatch):
        import app.main as main_module

        monkeypatch.setattr(
            main_module,
            "verify_frontend_build",
            lambda files: {
                "profile": "daytona_frontend_build",
                "passed": False,
                "failure_category": "infrastructure_failure",
                "checks": [
                    {
                        "name": "runtime_infrastructure",
                        "passed": False,
                        "detail": "RuntimeError: daytona down",
                    }
                ],
            },
        )
        files = [{"path": "frontend/src/App.vue", "content": "<template><main>ok</main></template>"}]
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": _source_hash(files),
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["passed"] is False
        assert body["warning"] == "infrastructure_failure"

    def test_builds_empty_files_rejected(self):
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": "x",
            "files": [],
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        assert response.json()["passed"] is False
        assert response.json()["warning"] == "policy_failure"

    def test_builds_duplicate_paths_rejected(self):
        files = [
            {"path": "frontend/src/App.vue", "content": "a"},
            {"path": "frontend/src/App.vue", "content": "b"},
        ]
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": _source_hash(files),
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        assert response.json()["passed"] is False
        assert response.json()["warning"] == "policy_failure"
