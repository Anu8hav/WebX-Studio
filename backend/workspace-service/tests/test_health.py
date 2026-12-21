from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
import pytest

from app.config import Settings, get_settings
from app.database import DatabaseUnavailable, get_database_settings, runtime_session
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


def test_readiness_is_distinct_from_liveness(monkeypatch):
    monkeypatch.delenv("RUNTIME_DATABASE_DSN", raising=False)
    monkeypatch.delenv("AUTH_DATABASE_DSN", raising=False)
    get_settings.cache_clear()
    try:
        assert client.get("/health").status_code == 200
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"detail": "RUNTIME_DATABASE_DSN is not configured"}
        assert "/ready" in client.get("/openapi.json").json()["paths"]
    finally:
        get_settings.cache_clear()


def test_database_configuration_is_validated_without_credentials(monkeypatch):
    runtime = "host=127.0.0.1 dbname=acceptance user=site_studio_runtime password=hidden"
    auth = "host=127.0.0.1 dbname=acceptance user=site_studio_auth password=hidden"
    cases = [
        (None, auth),
        (runtime, None),
        ("runtime-dsn password=hidden", auth),
        (runtime, "auth-dsn password=hidden"),
        (runtime, runtime),
    ]
    try:
        for runtime_value, auth_value in cases:
            for name, value in (
                ("RUNTIME_DATABASE_DSN", runtime_value),
                ("AUTH_DATABASE_DSN", auth_value),
            ):
                if value is None:
                    monkeypatch.delenv(name, raising=False)
                else:
                    monkeypatch.setenv(name, value)
            get_settings.cache_clear()
            with pytest.raises(DatabaseUnavailable) as error:
                get_database_settings()
            assert "hidden" not in str(error.value)
    finally:
        get_settings.cache_clear()


def test_readiness_reports_unreachable_database_without_credentials(monkeypatch):
    common = "host=127.0.0.1 port=1 dbname=acceptance password=hidden"
    monkeypatch.setenv("RUNTIME_DATABASE_DSN", common + " user=site_studio_runtime")
    monkeypatch.setenv("AUTH_DATABASE_DSN", common + " user=site_studio_auth")
    get_settings.cache_clear()
    try:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json()["detail"] == "RUNTIME_DATABASE_DSN is unavailable"
        assert "hidden" not in response.text
    finally:
        get_settings.cache_clear()


def test_admin_flag_must_be_server_controlled():
    dsn = "host=127.0.0.1 dbname=acceptance user=site_studio_runtime"
    with pytest.raises(ValueError, match="admin flag"):
        with runtime_session("user-id", dsn, is_platform_admin="true"):
            pass
