"""Candidate-bound previews through the API with a fake Daytona account."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest
from daytona.v0.common.errors import DaytonaNotFoundError
from fastapi.testclient import TestClient

from app.main import create_app
from app.models import compute_source_hash
from app.operations import Operations
from app.settings import get_settings
from tests.conftest import candidate_files, wait_until

HEADERS = {"X-Internal-Service-Key": "test-build-key-123"}
PATH = "/preview"
SIGNED_URL = "https://5173-mocked-secret-token.proxy.daytona.work/"


def preview_payload(**changes):
    files = candidate_files()
    return dict(
        {"run_id": "run-1", "project_id": "project-1", "candidate_id": "candidate-1",
         "source_hash": compute_source_hash(files), "files": files},
        **changes,
    )


def start(client, key="preview-command-1", **changes):
    return client.post(f"{PATH}/start", json=preview_payload(**changes),
                       headers={**HEADERS, "Idempotency-Key": key})


def status(client):
    return client.get(f"{PATH}/status", params={"run_id": "run-1"}, headers=HEADERS).json()


def stop(client):
    return client.post(f"{PATH}/stop", json={"run_id": "run-1"}, headers=HEADERS)


def url(client):
    return client.get(f"{PATH}/url", params={"run_id": "run-1"}, headers=HEADERS)


def test_preview_concurrent_replay_and_isolation(daytona, tmp_path, caplog):
    entered, release = Event(), Event()
    create = daytona.create.side_effect

    def slow_create(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return create(*args, **kwargs)

    daytona.create.side_effect = slow_create
    with TestClient(create_app()) as client, ThreadPoolExecutor() as threads:
        first = threads.submit(start, client)
        assert entered.wait(5)
        assert status(client)["status"] == "starting"
        second = threads.submit(start, client)
        release.set()
        metadata = first.result(5).json()
        assert second.result(5).json() == metadata
        row = Operations(get_settings().state_dir).get("preview", "preview-command-1")
        assert row["candidate_id"] == "candidate-1"
        assert row["source_hash"] == preview_payload()["source_hash"]
        daytona.create.assert_called_once()
        params = daytona.create.call_args.args[0]
        assert params.public is False
        assert params.env_vars == params.secrets == {}
        assert params.ttl_minutes > 0
        sandbox = daytona.sandboxes[metadata["sandbox_id"]]
        sandbox.create_signed_preview_url.return_value = Mock(url=SIGNED_URL)
        response = url(client)
        assert response.json() == {"preview_url": SIGNED_URL}
        assert response.headers["cache-control"] == "no-store"
        assert sandbox.create_signed_preview_url.call_args.kwargs["expires_in_seconds"] == 60
        commands = [call.args[1].command for call in sandbox.process.execute_session_command.call_args_list]
        assert any("DATABASE_URL=sqlite://" in command for command in commands)
        assert any("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS=.proxy.daytona.work" in command for command in commands)
        assert stop(client).status_code == stop(client).status_code == 200
        assert status(client)["status"] == "stopped"
        assert url(client).status_code == 404
    assert SIGNED_URL not in caplog.text
    assert b"mocked-secret-token" not in (tmp_path / "build-operations.sqlite3").read_bytes()


def test_hash_and_sandbox_binding_are_validated_before_creation(daytona):
    with TestClient(create_app()) as client:
        assert start(client, source_hash="0" * 64).status_code == 422
        assert start(client, sandbox_id="somebody-elses-sandbox").status_code == 409
        files = candidate_files() + [{"path": "sandbox.json", "content": '{"command":"arbitrary"}'}]
        assert start(client, files=files, source_hash=compute_source_hash(files)).status_code == 422
        daytona.create.assert_not_called()
        daytona.get.assert_not_called()


def test_new_binding_cleans_previous_sandbox_and_old_key_cannot_restore_it(daytona):
    with TestClient(create_app()) as client:
        first = start(client).json()
        assert start(client, candidate_id="candidate-2").status_code == 409
        assert start(client, sandbox_id=first["sandbox_id"]).json() == first
        second = start(client, "preview-command-2", candidate_id="candidate-2").json()
        assert Operations(get_settings().state_dir).get("preview", "preview-command-2")["candidate_id"] == "candidate-2"
        assert second["sandbox_id"] != first["sandbox_id"]
        assert first["sandbox_id"] not in daytona.sandboxes
        assert start(client).status_code == 409
        assert daytona.create.call_count == 2


def test_running_preview_recovers_and_expires_without_an_api_call(daytona):
    settings = get_settings()
    with TestClient(create_app(settings)) as client:
        original = start(client).json()
    with TestClient(create_app(settings)) as client:
        assert start(client).json() == original
        assert status(client) == original
        daytona.create.assert_called_once()
        store = Operations(settings.state_dir)
        store.query("UPDATE operations SET expires_at=0 WHERE kind='preview'")
        wait_until(lambda: original["sandbox_id"] not in daytona.sandboxes)
        assert status(client)["status"] == "expired"
        assert url(client).status_code == 404
        assert start(client).status_code == 503
        daytona.create.assert_called_once()


def test_start_failure_deletes_sandbox_and_replay_does_not_restart(daytona):
    create = daytona.create.side_effect

    def bad_install(*args, **kwargs):
        sandbox = create(*args, **kwargs)
        sandbox.process.exec.return_value.exit_code = 1
        return sandbox

    daytona.create.side_effect = bad_install
    with TestClient(create_app()) as client:
        assert start(client).status_code == 503
        wait_until(lambda: not daytona.sandboxes)
        assert status(client)["status"] == "failed"
        assert start(client).status_code == 503
        daytona.create.assert_called_once()


def test_stop_during_preview_launch_fences_late_success(daytona):
    create = daytona.create.side_effect
    entered, release = Event(), Event()

    def slow_install(*args, **kwargs):
        sandbox = create(*args, **kwargs)

        def blocked(*args, **kwargs):
            entered.set()
            assert release.wait(5)
            return Mock(exit_code=0, result="ok")

        sandbox.process.exec.side_effect = blocked
        return sandbox

    daytona.create.side_effect = slow_install
    with TestClient(create_app()) as client, ThreadPoolExecutor() as threads:
        request = threads.submit(start, client)
        try:
            assert entered.wait(5)
            sandbox = next(iter(daytona.sandboxes.values()))
            assert stop(client).status_code == 200
            assert request.result(5).status_code == 503
        finally:
            release.set()
        assert status(client)["status"] == "stopped"
        assert url(client).status_code == 404
        sandbox.process.create_session.assert_not_called()


def test_missing_sandbox_on_restart_never_creates_a_replacement(daytona):
    with TestClient(create_app()) as client:
        original = start(client).json()
    del daytona.sandboxes[original["sandbox_id"]]
    with TestClient(create_app()) as client:
        assert status(client)["status"] == "failed"
        assert start(client).status_code == 503
        assert url(client).status_code == 404
        daytona.create.assert_called_once()


def test_signing_failure_does_not_mark_sandbox_deleted(daytona):
    with TestClient(create_app()) as client:
        original = start(client).json()
        sandbox = daytona.sandboxes[original["sandbox_id"]]
        sandbox.create_signed_preview_url.side_effect = DaytonaNotFoundError("No preview link")
        assert url(client).status_code == 503
        assert stop(client).status_code == 200
        assert not daytona.sandboxes


@pytest.mark.parametrize("unsafe_url", [
    "https://platform.example.test/",
    "https://5173-token.proxy.daytona.work.platform.example/",
    "http://5173-token.proxy.daytona.work/",
    "https://user@5173-token.proxy.daytona.work/",
    "https://8000-token.proxy.daytona.work/",
])
def test_url_rejects_untrusted_origins(daytona, unsafe_url, caplog):
    with TestClient(create_app()) as client:
        sandbox = daytona.sandboxes[start(client).json()["sandbox_id"]]
        sandbox.create_signed_preview_url.return_value = Mock(url=unsafe_url)
        assert url(client).status_code == 503
    assert unsafe_url not in caplog.text
