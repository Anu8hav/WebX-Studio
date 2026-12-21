"""Keep integration tests offline even when a developer .env is present."""
import httpx
import pytest


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("External HTTP transport is disabled in tests")

    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CHECKPOINTS_DIR", str(tmp_path / "checkpoints"))
    monkeypatch.setenv("SITE_STUDIO_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reject)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject)
