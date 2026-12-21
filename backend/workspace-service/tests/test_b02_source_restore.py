"""B02 proof: persist, restore, restart, export and smoke-test a reviewed source tree."""
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg
import pytest

from source_fixture_b02 import (
    EXCLUDED_FIXTURE_FILES,
    SCHEMA_SUPPORT,
    TASK_APP_FILES,
    build_source_tree,
    extract_zip,
    fetch_tree,
    hash_tree,
    is_exportable,
    normalize_relative,
    persist_tree,
    revision_rows,
    runtime_connection,
    write_zip,
)

DB_TESTS = Path(__file__).resolve().parents[2] / "db" / "tests"
sys.path.insert(0, str(DB_TESTS))
import run_acceptance as acceptance  # noqa: E402

USER_A = "aaaaaaaa-0002-0000-0000-000000000002"
USER_B = "bbbbbbbb-0002-0000-0000-000000000002"
PROJECT_A = "aaaaaaaa-2000-0000-0000-000000000001"
PROJECT_B = "bbbbbbbb-2000-0000-0000-000000000001"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_B02_PROOF") != "1",
    reason="set RUN_B02_PROOF=1 to provision disposable PostgreSQL via Docker",
)


def mapped_port(container):
    return acceptance.run("docker", "port", container, "5432/tcp").strip().splitlines()[-1].rsplit(":", 1)[1]


def wait_ready(container):
    for _ in range(60):
        ready = subprocess.run(
            ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
             "-U", "acceptance_owner", "-d", "acceptance"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if ready.returncode == 0:
            return
        time.sleep(0.25)
    raise RuntimeError("PG16 did not become ready in 15 seconds")


@pytest.fixture(scope="module")
def b02_pg():
    if shutil.which("docker") is None:
        pytest.skip("docker is required for the disposable PG16 proof")

    owner_password = secrets.token_urlsafe(24)
    runtime_password = secrets.token_urlsafe(24)
    container = "sitestudio-b02-proof-" + secrets.token_hex(4)
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    logs = Path(tempfile.mkdtemp(prefix="b02-proof-", dir=log_root))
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
        wait_ready(container)
        acceptance.run("docker", "cp", str(acceptance.DB), f"{container}:/acceptance")

        def psql(sql):
            return acceptance.run(
                "docker", "exec", "-i", "-e", f"PGPASSWORD={owner_password}", container,
                "psql", "-X", "-qAt", "-U", "acceptance_owner", "-d", "acceptance",
                "-v", "ON_ERROR_STOP=1", sql=sql,
            )

        version = psql("SHOW server_version;")
        if not version.startswith("16."):
            raise RuntimeError("Expected PostgreSQL 16, got " + version)
        acceptance.apply_sql_files(
            container,
            sorted((acceptance.DB / "migrations").glob("*.sql"))
            + sorted((acceptance.DB / "tests").glob("*_test.sql")),
            logs,
        )
        psql(f"ALTER ROLE site_studio_runtime PASSWORD '{runtime_password}';")
        port = mapped_port(container)
        common = f"host=127.0.0.1 port={port} dbname=acceptance"
        yield {
            "container": container,
            "owner_password": owner_password,
            "runtime_dsn": f"{common} user=site_studio_runtime password={runtime_password}",
            "logs": logs,
            "psql": psql,
        }
    finally:
        if started:
            acceptance.run("docker", "rm", "-f", container)


def write_decoys(root):
    for relative, content in EXCLUDED_FIXTURE_FILES.items():
        try:
            clean = normalize_relative(relative)
        except ValueError:
            continue
        if not is_exportable(clean):
            path = root / clean
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")


def test_b02_source_persistence_restore_restart_and_export(b02_pg, tmp_path):
    original = tmp_path / "original"
    expected = build_source_tree(original)
    write_decoys(original)
    print(f"FIXTURE: {len(expected)} reviewed source files")
    print(f"FIXTURE: {len(TASK_APP_FILES)} files; Srudeep generated source not available locally")

    with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
        conn.execute(
            "DELETE FROM workspace.project_files WHERE project_id = %s", (PROJECT_A,)
        )
        persist_tree(conn, PROJECT_A, USER_A, {**TASK_APP_FILES, **EXCLUDED_FIXTURE_FILES}, 1)
        stored = fetch_tree(conn, PROJECT_A)
        revisions = revision_rows(conn, PROJECT_A)

    assert set(stored) == set(expected)
    assert len(revisions) == len(expected)
    assert {row[1] for row in revisions} == {1}
    assert {str(row[3]) for row in revisions} == {USER_A}
    assert stored["frontend/.gitkeep"] == ""
    assert "Café" in stored["README.md"]
    assert len(stored["backend/app/main.py"].splitlines()) > 20
    print(f"DB: {len(stored)} files persisted; {len(revisions)} revision rows; exclusions dropped")

    with pytest.raises(RuntimeError):
        with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
            persist_tree(conn, PROJECT_A, USER_A, {"_rollback/a.py": "a\n", "_rollback/b.py": ""}, 1)
            raise RuntimeError("forced rollback")
    with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
        after_rollback = fetch_tree(conn, PROJECT_A)
    assert after_rollback == stored
    print("ATOMIC: forced rollback left source tree unchanged")

    with runtime_connection(b02_pg["runtime_dsn"], USER_B) as conn:
        assert fetch_tree(conn, PROJECT_A) == {}
        assert fetch_tree(conn, PROJECT_B)
    with pytest.raises(psycopg.Error):
        with runtime_connection(b02_pg["runtime_dsn"], USER_B) as conn:
            conn.execute(
                "INSERT INTO workspace.project_files (project_id, file_path, content) "
                "VALUES (%s, 'steal.txt', 'x')",
                (PROJECT_A,),
            )
    with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
        assert fetch_tree(conn, PROJECT_A) == stored
    print("ISOLATION: cross-workspace read and write denied")

    with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
        columns = conn.execute(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'workspace' AND "
            "((table_name = 'project_files' AND column_name IN ('content', 'storage_uri')) OR "
            "(table_name = 'file_revisions' AND column_name IN ('content', 'storage_uri'))) "
            "ORDER BY table_name, column_name"
        ).fetchall()
        tables = {
            row[0] for row in conn.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema IN ('workspace', 'orchestration', 'build')"
            ).fetchall()
        }
        build_columns = {
            row[0] for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'build' AND table_name = 'builds'"
            ).fetchall()
        }
    assert len(columns) == 4
    assert all(row[2] == "text" for row in columns)
    assert {"project_messages", "project_plans", "project_snapshots"}.issubset(tables)
    assert not any("sandbox" in name for name in tables)
    assert "revision_id" not in build_columns
    print("BINARY: content/storage_uri are text; no bytea column; binary assets require external storage_uri")
    for key, value in SCHEMA_SUPPORT.items():
        print(f"SCHEMA: {key}: {value}")

    acceptance.run("docker", "restart", b02_pg["container"])
    wait_ready(b02_pg["container"])
    b02_pg["runtime_dsn"] = (
        f"host=127.0.0.1 port={mapped_port(b02_pg['container'])} dbname=acceptance "
        f"user=site_studio_runtime password={b02_pg['runtime_dsn'].split('password=')[1]}"
    )
    with runtime_connection(b02_pg["runtime_dsn"], USER_A) as conn:
        after_restart = fetch_tree(conn, PROJECT_A)
        assert len(revision_rows(conn, PROJECT_A)) == len(expected)
    assert after_restart == stored
    print("RESTART: source tree and revision rows persisted across container restart")

    restored = tmp_path / "restored"
    for relative, content in after_restart.items():
        path = restored / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    restored_hashes = hash_tree(restored)
    assert restored_hashes == expected
    assert (restored / "frontend/.gitkeep").stat().st_size == 0
    print(f"HASH: {len(expected)} original/restored SHA-256 values matched")
    print(f"HASH: README.md={expected['README.md']}")

    zip_path = write_zip(restored, tmp_path / "restored-source.zip")
    extracted = tmp_path / "extracted"
    extract_zip(zip_path, extracted)
    assert hash_tree(extracted) == expected
    assert not (extracted / ".env").exists()
    assert not (extracted / "frontend/node_modules").exists()
    assert not (extracted / "backend/__pycache__").exists()
    assert not (extracted / "backend/app/local_secret.py").exists()
    print(f"ZIP: {len(expected)} files re-extracted with matching SHA-256 values")

    for required in (
        "README.md", "docs/STARTUP.md", ".env.example", "frontend/package.json",
        "backend/requirements.txt", "db/schema.sql", "db/seed.sql",
    ):
        assert (extracted / required).is_file()
    startup = (extracted / "docs/STARTUP.md").read_text(encoding="utf-8")
    assert "DATABASE_URL" in startup and "uvicorn" in startup and "npm run dev" in startup
    print("MANIFEST: dependencies, schema, seed and startup instructions included")

    app_password = secrets.token_urlsafe(18)
    b02_pg["psql"](
        f"CREATE ROLE taskapp_b02 LOGIN PASSWORD '{app_password}'; "
        "CREATE DATABASE taskapp_b02 OWNER taskapp_b02;"
    )
    port = mapped_port(b02_pg["container"])
    sqlalchemy_url = (
        f"postgresql+psycopg://taskapp_b02:{app_password}@127.0.0.1:{port}/taskapp_b02"
    )
    smoke = """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
assert client.get('/health').json() == {'status': 'ok'}
for i in range(6):
    response = client.post('/tasks', json={'title': f'Task {i + 1} ✅'})
    assert response.status_code == 201, response.text
tasks = client.get('/tasks').json()
assert len(tasks) == 6, tasks
print('SMOKE: FastAPI CRUD created and read 6 PostgreSQL tasks')
"""
    env = os.environ.copy()
    env["DATABASE_URL"] = sqlalchemy_url
    env["PYTHONPATH"] = str(extracted / "backend")
    result = subprocess.run(
        [sys.executable, "-c", smoke], cwd=extracted / "backend", env=env,
        capture_output=True, text=True, check=True, timeout=180,
    )
    print(result.stdout.strip())

    frontend = extracted / "frontend"
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    assert npm is not None, "npm is required for the B02 frontend smoke test"
    subprocess.run(
        [npm, "install", "--prefer-offline", "--no-audit", "--no-fund"],
        cwd=frontend, capture_output=True, text=True, check=True, timeout=600,
    )
    subprocess.run(
        [npm, "run", "build"], cwd=frontend,
        capture_output=True, text=True, check=True, timeout=600,
    )
    assert (frontend / "dist/index.html").is_file()
    print("SMOKE: npm install and vite build passed")
