"""Build operation state, budgets and restart recovery with mocked Daytona."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from threading import Event
from unittest.mock import Mock

import pytest
from daytona.v0 import CreateSandboxFromSnapshotParams
from fastapi.testclient import TestClient

from app.lifecycle import Lifecycle
from app.main import create_app
from app.models import BuildRequest, compute_source_hash
from app.operations import Operations
from app.settings import get_settings
from tests.conftest import candidate_files, wait_until

AUTH = {"X-Internal-Service-Key": "test-build-key-123"}
BUILD_KEY = "build-operation-1"


def payload(**overrides):
    files = candidate_files()
    return dict(
        {"project_id": "project-1", "run_id": "run-1", "revision_id": "base-1", "files": files,
         "source_hash": compute_source_hash(files)},
        **overrides,
    )


def post(client, key=BUILD_KEY, **overrides):
    return client.post("/builds", json=payload(**overrides), headers={**AUTH, "Idempotency-Key": key})


def operation(client, key=BUILD_KEY):
    return client.get(f"/builds/operations/{key}", headers=AUTH).json()


def cancel(client, key=BUILD_KEY):
    return client.post(f"/builds/operations/{key}/cancel", headers=AUTH).json()


def test_concurrent_build_replay_and_exact_fingerprint_survive_restart(daytona):
    entered, release = Event(), Event()
    create = daytona.create.side_effect

    def slow_create(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return create(*args, **kwargs)

    daytona.create.side_effect = slow_create
    with TestClient(create_app()) as client, ThreadPoolExecutor() as threads:
        first = threads.submit(post, client, compliance_profile={"b": 2, "a": 1})
        try:
            assert entered.wait(5)
            replay = post(client, compliance_profile={"a": 1, "b": 2}, test_profile="static_only")
            assert replay.status_code == 202
            assert replay.json() == operation(client)
            assert replay.json()["result"] is None
            assert replay.json()["status"] == "running"
            assert datetime.fromisoformat(replay.json()["deadline_at"]).tzinfo
            assert post(client, compliance_profile={"b": 2, "a": 3}).status_code == 409
            assert post(client, files=list(reversed(candidate_files())),
                        compliance_profile={"b": 2, "a": 1}).status_code == 409
        finally:
            release.set()
        result = first.result(5).json()
        assert result["passed"] is True
        assert operation(client)["cleanup_status"] == "complete"
    with TestClient(create_app()) as client:
        assert post(client, compliance_profile={"a": 1, "b": 2}).json() == result
        assert cancel(client)["result"] == result
        daytona.create.assert_called_once()
        daytona.delete.assert_called_once()


@pytest.mark.parametrize("action", ["timeout", "cancel"])
def test_global_deadline_or_cancel_fences_late_commands_and_releases_build_slot(daytona, action):
    settings = replace(get_settings(), build_timeout_seconds=3, max_concurrent_builds=1)
    entered, release = Event(), Event()
    create = daytona.create.side_effect
    created = []

    def block_first_command(*args, **kwargs):
        sandbox = create(*args, **kwargs)
        created.append(sandbox)
        if len(created) == 1:
            def blocked(*args, **kwargs):
                entered.set()
                assert release.wait(8)
                return Mock(exit_code=0, result="ok")
            sandbox.process.exec.side_effect = blocked
        return sandbox

    daytona.create.side_effect = block_first_command
    with TestClient(create_app(settings)) as client, ThreadPoolExecutor() as threads:
        first = threads.submit(post, client)
        try:
            assert entered.wait(5)
            assert 0 < created[0].process.exec.call_args.kwargs["timeout"] < 3
            if action == "cancel":
                queued_key = "queued-cancelled"
                queued = threads.submit(post, client, queued_key)
                wait_until(lambda: operation(client, queued_key).get("status") == "queued")
                assert cancel(client, queued_key)["cleanup_status"] == "complete"
                assert queued.result(5).status_code == 503
                assert cancel(client)["status"] == "cancelled"
            assert first.result(5).status_code == 503
            assert operation(client)["status"] == ("timed_out" if action == "timeout" else "cancelled")
            assert operation(client)["result"] is None
            wait_until(lambda: operation(client)["cleanup_status"] == "complete")
            assert post(client, "new-build-key").json()["passed"] is True
        finally:
            release.set()
        assert operation(client)["result"] is None
        created[0].process.exec.assert_called_once()
        assert post(client).status_code == 503
        assert daytona.create.call_count == 2


def test_time_spent_in_queue_is_deducted_from_same_deadline(daytona):
    settings = replace(get_settings(), build_timeout_seconds=3, max_concurrent_builds=1)
    entered, release = Event(), Event()
    create = daytona.create.side_effect

    def block_create(*args, **kwargs):
        entered.set()
        assert release.wait(7)
        return create(*args, **kwargs)

    daytona.create.side_effect = block_create
    with TestClient(create_app(settings)) as client, ThreadPoolExecutor() as threads:
        first = threads.submit(post, client)
        try:
            assert entered.wait(5)
            queued_key = "queued-build-key"
            second = threads.submit(post, client, queued_key)
            wait_until(lambda: operation(client, queued_key).get("status") == "queued")
            assert first.result(5).status_code == 503
            assert second.result(5).status_code == 503
            assert operation(client, queued_key)["status"] == "timed_out"
            daytona.create.assert_called_once()
        finally:
            release.set()


def test_expired_queued_work_is_finalized_without_an_http_observer():
    lifecycle = Lifecycle(get_settings())
    with lifecycle.store.open():
        body = BuildRequest.model_validate(payload()).model_dump()
        row, _ = lifecycle.store.accept("build", BUILD_KEY, body, time.time() - 1)
        execution = Mock()

        async def run():
            await lifecycle.launch(row, execution)

        asyncio.run(run())
        finished = lifecycle.store.get("build", BUILD_KEY)
        assert finished["status"] == "timed_out"
        assert finished["cleanup_status"] == "complete"
        execution.assert_not_called()


def test_deadline_covers_normal_cleanup_and_confirms_deletion(daytona):
    settings = replace(get_settings(), build_timeout_seconds=3)
    deleting, release = Event(), Event()
    delete = daytona.delete.side_effect

    def slow_delete(*args, **kwargs):
        deleting.set()
        assert release.wait(8)
        return delete(*args, **kwargs)

    daytona.delete.side_effect = slow_delete
    with TestClient(create_app(settings)) as client, ThreadPoolExecutor() as threads:
        request = threads.submit(post, client)
        try:
            assert deleting.wait(5)
            assert request.result(5).status_code == 503
            assert operation(client)["status"] == "timed_out"
            assert operation(client)["result"] is None
            assert operation(client)["cleanup_status"] == "pending"
        finally:
            release.set()
        wait_until(lambda: operation(client)["cleanup_status"] == "complete")
        daytona.delete.assert_called_once()


@pytest.mark.parametrize("kind", ["build", "preview"])
def test_restart_reconciles_ambiguous_sandbox_creation_without_redispatch(daytona, kind):
    settings = get_settings()
    store = Operations(settings.state_dir)
    binding = BuildRequest.model_validate(payload()).model_dump()
    name = "durable-name-before-provider-ack"
    key = BUILD_KEY if kind == "build" else "preview-command-1"
    if kind == "preview":
        binding = {key: value for key, value in binding.items() if key in {"project_id", "run_id", "source_hash", "files"}}
        binding["candidate_id"] = "candidate-1"
    with store.open():
        store.accept(kind, key, binding, time.time() + 60)
        if kind == "build":
            store.query("UPDATE operations SET status='running' WHERE kind='build'")
        assert store.reserve_sandbox(kind, key, name)
        sandbox = daytona.create(CreateSandboxFromSnapshotParams(name=name), timeout=5)
    daytona.create.reset_mock()
    with TestClient(create_app(settings)) as client:
        wait_until(lambda: store.get(kind, key)["cleanup_status"] == "complete")
        row = store.get(kind, key)
        assert row["status"] == "failed"
        assert row["sandbox_id"] == sandbox.id
        assert row["result"] is None
        if kind == "build":
            assert post(client, key).status_code == 503
            assert operation(client)["status"] == "failed"
        else:
            response = client.post("/preview/start", json=binding, headers={**AUTH, "Idempotency-Key": key})
            assert response.status_code == 503
        daytona.create.assert_not_called()
        daytona.delete.assert_called_once()


def test_unknown_create_outcome_never_confirms_missing_sandbox_or_retries_execution(daytona):
    daytona.create.side_effect = TimeoutError("Uncertain provider response")
    with TestClient(create_app()) as client:
        assert post(client).status_code == 200
        assert operation(client)["result"]["passed"] is False
        assert operation(client)["cleanup_status"] == "failed"
        assert cancel(client)["cleanup_status"] == "failed"
        assert post(client).json() == operation(client)["result"]
        daytona.create.assert_called_once()


def test_state_directory_cannot_have_two_active_service_owners():
    with TestClient(create_app()), pytest.raises(RuntimeError, match="active owner"):
        with TestClient(create_app()):
            pytest.fail("Second service must fail to acquire the state directory")


def test_failed_cleanup_is_retryable_and_never_returns_a_passing_result(daytona):
    delete = daytona.delete.side_effect
    daytona.delete.side_effect = RuntimeError("Provider busy")
    with TestClient(create_app()) as client:
        assert post(client).status_code == 503
        assert operation(client)["status"] == "failed"
        assert operation(client)["result"] is None
        assert operation(client)["cleanup_status"] == "failed"
        daytona.delete.side_effect = delete
        assert cancel(client)["cleanup_status"] == "complete"
        assert not daytona.sandboxes
        assert post(client).status_code == 503
        daytona.create.assert_called_once()
