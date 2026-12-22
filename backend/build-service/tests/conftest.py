"""Pytest configuration for the Build Service.

Tests control credentials through monkeypatched environment, never the local
``.env``. ``get_settings`` is lru-cached, so it is cleared around each test to
avoid stale credentials/state leaking between tests.
"""

from __future__ import annotations

import time
import uuid
from unittest.mock import Mock

import httpx
import pytest
from daytona.v0.common.errors import DaytonaNotFoundError

from app.settings import get_settings


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise AssertionError("Live Daytona and network transports are disabled during tests")

    monkeypatch.setattr("app.sandbox.Daytona", offline)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", offline)
    monkeypatch.setenv("BUILD_SERVICE_INTERNAL_KEY", "test-build-key-123")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SITE_STUDIO_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("DAYTONA_API_KEY", "")
    monkeypatch.setenv("DAYTONA_PREVIEW_DOMAIN", "proxy.daytona.work")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def candidate_files():
    return [
        {"path": "frontend/package.json", "content": '{"scripts":{"build":"vite build"},"dependencies":{"vue":"^3.5.0"}}'},
        {"path": "backend/requirements.txt", "content": "fastapi==0.168.3\n"},
    ]


def wait_until(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "Condition did not become true"
        time.sleep(0.01)


@pytest.fixture
def daytona(monkeypatch):
    provider = Mock()
    provider.sandboxes = {}

    def create(params, *, timeout):
        sandbox = Mock(id=str(uuid.uuid4()), state="started", public=params.public)
        sandbox.name = params.name
        sandbox.process.exec.return_value = Mock(exit_code=0, result="ok")
        provider.sandboxes[sandbox.id] = sandbox
        return sandbox

    def get(identifier, *, request_timeout):
        for sandbox in list(provider.sandboxes.values()):
            if identifier in (sandbox.id, sandbox.name):
                return sandbox
        raise DaytonaNotFoundError("Sandbox not found")

    def delete(sandbox, *, timeout, wait):
        assert wait is True
        provider.sandboxes.pop(sandbox.id, None)

    provider.create.side_effect = create
    provider.get.side_effect = get
    provider.delete.side_effect = delete
    monkeypatch.setattr("app.sandbox.Daytona", lambda: Mock(v0=provider))
    return provider
