"""Pytest configuration for the Build Service.

Tests control credentials through monkeypatched environment, never the local
``.env``. ``get_settings`` is lru-cached, so it is cleared around each test to
avoid stale credentials/state leaking between tests.
"""

from __future__ import annotations

import pytest

from app.settings import get_settings


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch):
    monkeypatch.setenv("BUILD_SERVICE_INTERNAL_KEY", "test-build-key-123")
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
