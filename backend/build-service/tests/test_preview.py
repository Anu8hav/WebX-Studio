"""Preview lifecycle tests: endpoints (fake manager) and mocked Daytona."""

from __future__ import annotations

import time
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.preview import PreviewManager, PreviewSession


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


class TestPreviewEndpoints:
    def test_preview_lifecycle(self):
        manager = FakePreviewManager()
        with TestClient(create_app(preview_manager=manager)) as client:
            started = client.post(
                "/preview/start",
                json={"run_id": "run-preview", "files": [{"path": "x", "content": "y"}]},
                headers=_headers(),
            )
            assert started.status_code == 200
            assert started.json()["status"] == "running"
            assert len(manager.started) == 1

            metadata = client.get("/preview/status?run_id=run-preview", headers=_headers()).json()
            assert metadata["status"] == "running"

            url = client.get("/preview/url?run_id=run-preview", headers=_headers()).json()
            assert url["preview_url"] == manager.url

            stopped = client.post("/preview/stop", json={"run_id": "run-preview"}, headers=_headers())
            assert stopped.status_code == 200
            assert manager.stopped == ["run-preview"]

    def test_preview_start_requires_run_id(self):
        with TestClient(_app()) as client:
            response = client.post("/preview/start", json={}, headers=_headers())
        assert response.status_code == 422


class TestPreviewManager:
    def _sandbox(self, *, install_ok=True):
        sandbox = Mock()
        sandbox.id = "sbx-live"
        sandbox.get_work_dir.return_value = "/workspace"
        sandbox.process.exec.return_value = Mock(exit_code=0)
        install = Mock(passed=install_ok, output="install done")
        sandbox.process.exec.return_value = Mock(exit_code=0, result="ok")
        sandbox.fs.create_folder.return_value = None
        sandbox.fs.upload_file.return_value = None
        preview_url = Mock()
        preview_url.url = "https://preview.example.test/live"
        sandbox.create_signed_preview_url.return_value = preview_url
        sandbox._install = install
        return sandbox

    def test_start_uploads_installs_and_starts_vite(self):
        sandbox = self._sandbox()
        client = Mock()
        client.v0.create.return_value = sandbox
        runner = Mock()
        runner.execute_result.return_value = sandbox._install

        with patch("app.preview.Daytona", return_value=client), patch(
            "app.preview.DaytonaSandbox", return_value=runner
        ), patch("app.preview.time.sleep"):
            manager = PreviewManager()
            metadata = manager.start(
                "run-1",
                [{"path": "frontend/package.json", "content": "{}"}],
            )

        assert metadata["status"] == "running"
        assert metadata["sandbox_id"] == "sbx-live"
        assert metadata["port"] == 5173
        runner.upload_project.assert_called_once()
        requests = [
            call.args[1]
            for call in sandbox.process.execute_session_command.call_args_list
        ]
        assert all(request.run_async for request in requests)
        assert any("uvicorn app.main:app" in r.command for r in requests)
        assert any("--port 5173" in r.command for r in requests)
        assert manager.signed_url("run-1") == "https://preview.example.test/live"

        manager.stop("run-1")
        client.v0.delete.assert_called_once_with(sandbox)

    def test_install_failure_deletes_sandbox(self):
        sandbox = self._sandbox(install_ok=False)
        client = Mock()
        client.v0.create.return_value = sandbox
        runner = Mock()
        runner.execute_result.return_value = Mock(passed=False, output="missing dep")

        with patch("app.preview.Daytona", return_value=client), patch(
            "app.preview.DaytonaSandbox", return_value=runner
        ):
            manager = PreviewManager()
            try:
                manager.start("run-2", [{"path": "frontend/package.json", "content": "{}"}])
                raise AssertionError("expected RuntimeError")
            except RuntimeError:
                pass
        client.v0.delete.assert_called_once_with(sandbox)

    def test_invalid_sandbox_profile_is_rejected_before_creation(self):
        client = Mock()
        with patch("app.preview.Daytona", return_value=client):
            manager = PreviewManager()
            try:
                manager.start(
                    "run-invalid-profile",
                    [{"path": "sandbox.json", "content": '{"version":1,"command":"run arbitrary code"}'}],
                )
                raise AssertionError("expected ValueError")
            except ValueError:
                pass
        client.v0.create.assert_not_called()

    def test_reattaches_to_existing_sandbox(self):
        sandbox = self._sandbox()
        client = Mock()
        client.v0.get.return_value = sandbox

        with patch("app.preview.Daytona", return_value=client), patch("app.preview.time.sleep"):
            manager = PreviewManager()
            metadata = manager.start(
                "run-3",
                [{"path": "frontend/package.json", "content": "{}"}],
                sandbox_id="sbx-live",
            )

        assert metadata["sandbox_id"] == "sbx-live"
        client.v0.get.assert_called_once_with("sbx-live")
        client.v0.create.assert_not_called()

    def test_lazy_init_no_daytona_at_construction(self):
        with patch("app.preview.Daytona") as daytona:
            manager = PreviewManager()
            daytona.assert_not_called()
            assert manager._client is None

    def test_expired_session_is_deleted_and_not_reused(self):
        client = Mock()
        session = PreviewSession(
            sandbox=Mock(),
            sandbox_id="sbx-expired",
            session_id="preview-expired",
            expires_at_epoch=time.monotonic() - 1,
        )
        with patch("app.preview.Daytona", return_value=client):
            manager = PreviewManager(ttl_seconds=60)
            manager._sessions["run-expired"] = session

            assert manager.status("run-expired") == {"status": "not_started"}
            client.v0.delete.assert_called_once_with(session.sandbox)
            assert manager._sessions == {}
            with pytest.raises(KeyError):
                manager.signed_url("run-expired")
            client.v0.delete.assert_called_once()
