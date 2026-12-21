import base64

import bcrypt
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings


client = TestClient(main.app, raise_server_exceptions=False)


def auth_header(username="member_a@example.test", password="pw"):
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv(
        "RUNTIME_DATABASE_DSN",
        "host=127.0.0.1 dbname=test user=site_studio_runtime",
    )
    monkeypatch.setenv(
        "AUTH_DATABASE_DSN",
        "host=127.0.0.1 dbname=test user=site_studio_auth",
    )
    get_settings.cache_clear()
    main.clear_attempts("testclient")
    yield
    get_settings.cache_clear()
    main.clear_attempts("testclient")


def test_projects_require_basic_auth():
    response = client.get("/projects")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Basic"
    assert response.json() == {"detail": "Invalid credentials"}


def test_authenticated_projects_use_verified_identity(monkeypatch):
    user_id = "aaaaaaaa-0002-0000-0000-000000000002"
    encoded = bcrypt.hashpw(b"pw", bcrypt.gensalt(rounds=4)).decode()
    monkeypatch.setattr(main, "lookup_credentials", lambda email, dsn: (user_id, encoded))
    seen = {}

    def load(user_id_arg, dsn):
        seen["args"] = (user_id_arg, dsn)
        return [{"id": "p1", "name": "Project A"}]

    monkeypatch.setattr(main, "load_projects", load)
    response = client.get("/projects", headers=auth_header())
    assert response.status_code == 200
    assert response.json() == [{"id": "p1", "name": "Project A"}]
    assert seen["args"] == (
        user_id,
        "host=127.0.0.1 dbname=test user=site_studio_runtime",
    )


def test_invalid_password_is_uniform(monkeypatch):
    encoded = bcrypt.hashpw(b"different", bcrypt.gensalt(rounds=4)).decode()
    monkeypatch.setattr(
        main, "lookup_credentials", lambda email, dsn: ("user-id", encoded)
    )
    response = client.get("/projects", headers=auth_header(password="wrong"))
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_repeated_failures_stop_credential_lookups(monkeypatch):
    calls = []

    def lookup(email, dsn):
        calls.append(email)
        return None

    monkeypatch.setattr(main, "lookup_credentials", lookup)
    responses = [client.get("/projects", headers=auth_header()) for _ in range(6)]
    assert [response.status_code for response in responses] == [401] * 6
    assert len(calls) == 5
