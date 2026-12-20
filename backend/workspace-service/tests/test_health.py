from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.main import app, unhandled_error_handler, validation_error_handler


client = TestClient(app, raise_server_exceptions=False)


def test_health_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "workspace-service"}


def test_openapi_available() -> None:
    assert client.get("/docs").status_code == 200
    response = client.get("/openapi.json")
    assert response.status_code == 200
    body = response.json()
    assert body["info"]["title"] == "Site Studio Workspace Service"
    assert "/health" in body["paths"]


def test_cors_is_explicit() -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    denied = client.get("/health", headers={"Origin": "https://unknown.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in denied.headers


def test_cors_config_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://example.test,https://other.test")
    assert Settings(_env_file=None).cors_origin_list == [
        "https://example.test", "https://other.test"
    ]
    monkeypatch.setenv("CORS_ORIGINS", " * ")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_validation_error_is_safe() -> None:
    probe = FastAPI()

    @probe.get("/needs-int")
    def needs_int(q: int) -> dict[str, int]:
        return {"q": q}

    probe.add_exception_handler(RequestValidationError, validation_error_handler)
    local = TestClient(probe, raise_server_exceptions=False)
    response = local.get("/needs-int", params={"q": "bad"})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request"}


def test_unhandled_error_is_safe() -> None:
    probe = FastAPI()

    @probe.get("/_boom")
    def _boom() -> None:
        raise RuntimeError("secret=should-not-leak")

    probe.add_exception_handler(Exception, unhandled_error_handler)
    response = TestClient(probe, raise_server_exceptions=False).get("/_boom")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text
    assert "Traceback" not in response.text
