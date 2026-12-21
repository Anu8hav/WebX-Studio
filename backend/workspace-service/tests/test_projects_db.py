"""B02 integration: real PG16, real roles, real Basic auth through FastAPI."""
import base64
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bcrypt
import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings
from app.database import runtime_session

DB_TESTS = Path(__file__).resolve().parents[2] / "db" / "tests"
sys.path.insert(0, str(DB_TESTS))
import run_acceptance as acceptance  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION") != "1",
    reason="set RUN_DB_INTEGRATION=1 to provision disposable PostgreSQL via Docker",
)

USER_A = "aaaaaaaa-0002-0000-0000-000000000002"
USER_B = "bbbbbbbb-0002-0000-0000-000000000002"
PASSWORD_A = "B02-pass-a"
PASSWORD_B = "B02-pass-b"


def basic(username, password):
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


@pytest.fixture(scope="module")
def service_db():
    if shutil.which("docker") is None:
        pytest.skip("docker is required for the disposable PG16 integration test")

    owner_password = secrets.token_urlsafe(24)
    runtime_password = secrets.token_urlsafe(24)
    auth_password = secrets.token_urlsafe(24)
    container = "sitestudio-b02-" + secrets.token_hex(4)
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    logs = Path(tempfile.mkdtemp(prefix="b02-", dir=log_root))
    started = False
    try:
        acceptance.verify_preserved_files()
        acceptance.run(
            "docker", "run", "-d", "--name", container, "-p", "127.0.0.1::5432",
            "-e", "POSTGRES_USER=acceptance_owner",
            "-e", f"POSTGRES_PASSWORD={owner_password}",
            "-e", "POSTGRES_DB=acceptance", "postgres:16",
        )
        started = True
        port = acceptance.run("docker", "port", container, "5432/tcp").strip().splitlines()[-1]
        port = port.rsplit(":", 1)[1]
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                 "-U", "acceptance_owner", "-d", "acceptance"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("PG16 did not become ready in 15 seconds")

        acceptance.run("docker", "cp", str(acceptance.DB), f"{container}:/acceptance")
        version = acceptance.run(
            "docker", "exec", "-i", "-e", f"PGPASSWORD={owner_password}", container,
            "psql", "-X", "-qAt", "-U", "acceptance_owner", "-d", "acceptance",
            "-v", "ON_ERROR_STOP=1", sql="SHOW server_version;",
        )
        if not version.startswith("16."):
            raise RuntimeError("Expected PostgreSQL 16, got " + version)

        acceptance.apply_sql_files(
            container,
            sorted((acceptance.DB / "migrations").glob("*.sql"))
            + sorted((acceptance.DB / "tests").glob("*_test.sql")),
            logs,
        )
        acceptance.run(
            "docker", "exec", "-i", "-e", f"PGPASSWORD={owner_password}", container,
            "psql", "-X", "-qAt", "-U", "acceptance_owner", "-d", "acceptance",
            "-v", "ON_ERROR_STOP=1",
            sql=f"ALTER ROLE site_studio_runtime PASSWORD '{runtime_password}'; "
                f"ALTER ROLE site_studio_auth PASSWORD '{auth_password}';",
        )

        common = f"host=127.0.0.1 port={port} dbname=acceptance"
        admin_dsn = f"{common} user=acceptance_owner password={owner_password}"
        runtime_dsn = f"{common} user=site_studio_runtime password={runtime_password}"
        auth_dsn = f"{common} user=site_studio_auth password={auth_password}"

        with psycopg.connect(auth_dsn) as conn:
            for user_id, password in ((USER_A, PASSWORD_A), (USER_B, PASSWORD_B)):
                encoded = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=4)).decode()
                conn.execute("SELECT app.auth_set_password(%s, %s)", (user_id, encoded))

        yield {
            "admin_dsn": admin_dsn,
            "runtime_dsn": runtime_dsn,
            "auth_dsn": auth_dsn,
            "logs": logs,
        }
    finally:
        if started:
            acceptance.run("docker", "rm", "-f", container)


@pytest.fixture
def configured(service_db, monkeypatch):
    monkeypatch.setenv("RUNTIME_DATABASE_DSN", service_db["runtime_dsn"])
    monkeypatch.setenv("AUTH_DATABASE_DSN", service_db["auth_dsn"])
    get_settings.cache_clear()
    main.clear_attempts("testclient")
    yield service_db
    get_settings.cache_clear()
    main.clear_attempts("testclient")


def test_authenticated_request_is_workspace_scoped(configured):
    client = TestClient(main.app)
    a = client.get("/projects", headers=basic("member_a@example.test", PASSWORD_A))
    b = client.get("/projects", headers=basic("member_b@example.test", PASSWORD_B))
    assert a.status_code == 200
    assert b.status_code == 200
    names_a = {project["name"] for project in a.json()}
    names_b = {project["name"] for project in b.json()}
    assert "Project A" in names_a
    assert "Project B" not in names_a
    assert "Project B" in names_b
    assert "Project A" not in names_b


def test_wrong_password_is_denied(configured):
    client = TestClient(main.app)
    response = client.get("/projects", headers=basic("member_a@example.test", "wrong"))
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_identity_does_not_leak_into_a_fresh_runtime_session(configured):
    client = TestClient(main.app)
    assert client.get(
        "/projects", headers=basic("member_a@example.test", PASSWORD_A)
    ).status_code == 200
    with psycopg.connect(configured["runtime_dsn"]) as conn:
        user_id = conn.execute("SELECT app.current_user_id()").fetchone()[0]
        admin = conn.execute("SELECT app.is_platform_admin()").fetchone()[0]
    assert user_id is None
    assert admin is False


def test_readiness_checks_configured_database_roles(configured):
    response = TestClient(main.app).get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_runtime_session_commits_rolls_back_and_clears_identity(configured):
    marker = "b04-" + secrets.token_hex(8)
    dsn = configured["runtime_dsn"]

    with runtime_session(USER_A, dsn) as conn:
        conn.execute(
            "INSERT INTO orchestration.project_messages "
            "(project_id, user_id, role, content) VALUES (%s, %s, 'user', %s)",
            ("aaaaaaaa-2000-0000-0000-000000000001", USER_A, marker),
        )
        identity = conn.execute(
            "SELECT app.current_user_id(), app.is_platform_admin()"
        ).fetchone()
    assert (str(identity[0]), identity[1]) == (USER_A, False)

    with runtime_session(USER_A, dsn) as conn:
        committed = conn.execute(
            "SELECT count(*) FROM orchestration.project_messages WHERE content = %s",
            (marker,),
        ).fetchone()[0]
    assert committed == 1

    with pytest.raises(RuntimeError, match="force rollback"):
        with runtime_session(USER_A, dsn) as conn:
            conn.execute(
                "INSERT INTO orchestration.project_messages "
                "(project_id, user_id, role, content) VALUES (%s, %s, 'user', %s)",
                ("aaaaaaaa-2000-0000-0000-000000000001", USER_A, marker + "-rollback"),
            )
            raise RuntimeError("force rollback")

    with runtime_session(USER_A, dsn) as conn:
        rolled_back = conn.execute(
            "SELECT count(*) FROM orchestration.project_messages WHERE content = %s",
            (marker + "-rollback",),
        ).fetchone()[0]
    assert rolled_back == 0

    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "SELECT app.current_user_id(), app.is_platform_admin()"
        ).fetchone() == (None, False)


def test_auth_and_runtime_database_roles_are_separate(configured):
    with psycopg.connect(configured["auth_dsn"]) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("SELECT 1 FROM workspace.projects LIMIT 1")
    with psycopg.connect(configured["runtime_dsn"]) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("SELECT * FROM app.auth_lookup('member_a@example.test')")
