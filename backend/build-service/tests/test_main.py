"""Build Service API tests: health, readiness, authentication and size limits.

Fully mocked: no Daytona credentials required.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.preview import PreviewManager


class FakePreviewManager:
    def __init__(self) -> None:
        self.started = []
        self.stopped = []
        self.url = "https://preview.example.test/signed"

    def start(self, run_id, files, sandbox_id=None):
        self.started.append((run_id, files, sandbox_id))
        return {"status": "running", "sandbox_id": "sbx-1", "port": 5173, "expires_at": "later"}

    def status(self, run_id):
        return {"status": "running", "sandbox_id": "sbx-1", "port": 5173, "expires_at": "later"}

    def signed_url(self, run_id):
        return self.url

    def stop(self, run_id):
        self.stopped.append(run_id)


def _app():
    return create_app(preview_manager=FakePreviewManager())


def _headers():
    return {"X-Internal-Service-Key": "test-build-key-123"}


class TestHealthReadiness:
    def test_health_returns_ok(self):
        with TestClient(_app()) as client:
            response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "build-service"}

    def test_readiness_returns_ok(self):
        with TestClient(_app()) as client:
            response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "build-service"}


class TestAuthentication:
    def test_builds_requires_internal_key(self):
        with TestClient(_app()) as client:
            response = client.post("/builds", json={})
        assert response.status_code == 401

    def test_builds_rejects_wrong_key(self):
        with TestClient(_app()) as client:
            response = client.post(
                "/builds", json={}, headers={"X-Internal-Service-Key": "wrong"}
            )
        assert response.status_code == 401

    def test_preview_endpoints_require_key(self):
        with TestClient(_app()) as client:
            assert client.post("/preview/start", json={"run_id": "r"}).status_code == 401
            assert client.get("/preview/status?run_id=r").status_code == 401
            assert client.get("/preview/url?run_id=r").status_code == 401
            assert client.post("/preview/stop", json={"run_id": "r"}).status_code == 401


class TestBuilds:
    def test_builds_with_auth_returns_result(self, monkeypatch):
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
                    {"name": "frontend_build", "passed": True, "detail": "ok"},
                ],
            },
        )
        files = [
            {
                "path": "frontend/src/App.vue",
                "content": "<template><main>ok</main></template>",
            }
        ]
        import hashlib, json

        canonical = [
            {
                "path": f["path"],
                "content_hash": hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
            }
            for f in sorted(files, key=lambda x: x["path"])
        ]
        source_hash = hashlib.sha256(
            json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("utf-8")
        ).hexdigest()
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": source_hash,
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["provider"] == "daytona"
        assert body["passed"] is True
        assert body["profile"] == "daytona_frontend_build"
        assert body["build_id"].startswith("daytona-")

    def test_builds_rejects_invalid_path(self):
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": "x",
            "files": [{"path": "../escape.env", "content": "secret"}],
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["passed"] is False
        assert body["warning"] == "policy_failure"

    def test_builds_rejects_source_hash_mismatch(self):
        files = [
            {"path": "frontend/src/App.vue", "content": "<template><main>ok</main></template>"}
        ]
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": "definitely-wrong-hash",
            "files": files,
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["passed"] is False
        assert body["warning"] == "policy_failure"
        assert any("Source hash mismatch" in d["message"] for d in body["diagnostics"])

    def test_request_too_large_returns_413(self):
        big = "x" * (2 * 1024 * 1024)  # 2 MiB > 1 MiB default
        payload = {
            "project_id": "p",
            "run_id": "r",
            "revision_id": "rev",
            "source_hash": "x",
            "files": [{"path": "frontend/src/App.vue", "content": big}],
        }
        with TestClient(_app()) as client:
            response = client.post("/builds", json=payload, headers=_headers())
        assert response.status_code == 413

    def test_service_starts_without_daytona_credentials(self):
        from unittest.mock import patch

        # Construction alone must not touch Daytona (lazy initialization).
        with patch("app.sandbox.Daytona") as sandbox_daytona, patch(
            "app.preview.Daytona"
        ) as preview_daytona:
            assert create_app() is not None
            sandbox_daytona.assert_not_called()
            preview_daytona.assert_not_called()
            m = PreviewManager()
            assert m._client is None
            sandbox_daytona.assert_not_called()
            preview_daytona.assert_not_called()
