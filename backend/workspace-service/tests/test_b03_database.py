"""B03 integration: real PG16, restricted runtime role, deterministic adapter."""
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest

from app.b03_service import (
    DeterministicAgentAdapter,
    _record_message,
    append_message,
    approve_plan,
    create_snapshot,
    link_build,
    load_project_state,
    restore_project,
    runtime_session,
    save_sources,
)

DB_TESTS = Path(__file__).resolve().parents[2] / "db" / "tests"
sys.path.insert(0, str(DB_TESTS))
import run_acceptance as acceptance  # noqa: E402

USER_A = "aaaaaaaa-0002-0000-0000-000000000002"
USER_B = "bbbbbbbb-2000-0000-0000-000000000002"
PROJECT_A = "aaaaaaaa-2000-0000-0000-000000000001"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_B03_PROOF") != "1",
    reason="set RUN_B03_PROOF=1 to provision disposable PostgreSQL via Docker",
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
def b03_pg():
    if shutil.which("docker") is None:
        pytest.skip("docker is required for the disposable PG16 B03 proof")

    owner_password = secrets.token_urlsafe(24)
    runtime_password = secrets.token_urlsafe(24)
    container = "sitestudio-b03-" + secrets.token_hex(4)
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    logs = Path(tempfile.mkdtemp(prefix="b03-", dir=log_root))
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
        dsn = (
            f"host=127.0.0.1 port={port} dbname=acceptance "
            f"user=site_studio_runtime password={runtime_password}"
        )
        owner_dsn = (
            f"host=127.0.0.1 port={port} dbname=acceptance "
            f"user=acceptance_owner password={owner_password}"
        )
        yield {"dsn": dsn, "owner_dsn": owner_dsn, "logs": logs}
    finally:
        if started:
            acceptance.run("docker", "rm", "-f", container)


class CaptureAdapter:
    def __init__(self):
        self.payload = None

    def restore(self, payload):
        self.payload = payload
        return DeterministicAgentAdapter().restore(payload)


def test_b03_backend_integration(b03_pg):
    dsn = b03_pg["dsn"]
    original = {
        "src/main.py": "print('café')\n# line two\n",
        "README.md": "# B03 demo\nReopen and continue.\n",
        "empty.txt": "",
    }

    assert save_sources(USER_A, PROJECT_A, original, 1, dsn) == 3
    snapshot = create_snapshot(USER_A, PROJECT_A, "b03-service-v1", dsn)
    assert snapshot["source_revision"] >= 2
    assert snapshot["file_count"] >= 3
    message_id = append_message(USER_A, PROJECT_A, "Reopen café project", dsn)
    plan = approve_plan(USER_A, PROJECT_A, {"steps": ["restore", "continue"]}, dsn)

    build_id = "eeeeeeee-5000-0000-0000-000000000003"
    with psycopg.connect(b03_pg["owner_dsn"]) as conn:
        conn.execute("DELETE FROM build.builds WHERE id = %s", (build_id,))
        conn.execute(
            "INSERT INTO build.builds (id, project_id, status) VALUES (%s, %s, 'pending')",
            (build_id, PROJECT_A),
        )
    with runtime_session(USER_A, dsn) as conn:
        assert conn.execute(
            "SELECT has_table_privilege(current_user, 'orchestration.project_messages', 'INSERT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_table_privilege(current_user, 'orchestration.project_plans', 'INSERT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_table_privilege(current_user, 'workspace.project_snapshots', 'INSERT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege(current_user, 'build.builds', 'source_snapshot_id', 'UPDATE')"
        ).fetchone()[0] is True
    link_build(USER_A, build_id, snapshot["id"], dsn)

    state = load_project_state(USER_A, PROJECT_A, dsn)
    assert any(item["content"] == "Reopen café project" for item in state["conversation"])
    assert state["approved_plan"]["revision"] == plan["revision"]
    assert state["snapshot"]["id"] == snapshot["id"]
    with runtime_session(USER_A, dsn) as conn:
        linked = conn.execute(
            "SELECT source_snapshot_id FROM build.builds WHERE id = %s", (build_id,)
        ).fetchone()[0]
    assert str(linked) == snapshot["id"]

    adapter = CaptureAdapter()
    restored = restore_project(USER_A, PROJECT_A, adapter, snapshot["id"], dsn)
    print(f"B03: restored {restored['file_count']} files from snapshot {snapshot['id']}")
    assert adapter.payload["files"]["src/main.py"] == original["src/main.py"]
    assert adapter.payload["files"]["empty.txt"] == ""
    assert adapter.payload["approved_plan"]["revision"] == plan["revision"]

    # Reopen, continue, then prove snapshot pinning after a later source edit.
    assert save_sources(USER_A, PROJECT_A, {"src/main.py": "print('updated')\n"}, 2, dsn) == 1
    _record_message(USER_A, PROJECT_A, "assistant", "Restored in fresh sandbox", dsn)
    pinned = CaptureAdapter()
    restore_project(USER_A, PROJECT_A, pinned, snapshot["id"], dsn)
    assert pinned.payload["files"]["src/main.py"] == original["src/main.py"]
    continued = load_project_state(USER_A, PROJECT_A, dsn)
    contents = [item["content"] for item in continued["conversation"]]
    assert "Reopen café project" in contents
    assert "Restored in fresh sandbox" in contents
    print("B03: reopened conversation and approved plan persisted; snapshot stayed pinned")

    with runtime_session(USER_A, dsn) as conn:
        revisions = conn.execute(
            "SELECT f.file_path, r.revision_number FROM workspace.file_revisions r "
            "JOIN workspace.project_files f ON f.id = r.file_id "
            "WHERE f.project_id = %s AND f.file_path = 'src/main.py' ORDER BY r.revision_number",
            (PROJECT_A,),
        ).fetchall()
    assert [row[1] for row in revisions] == [1, 2]
    print(f"B03: message={message_id}; source revisions tracked 1 -> 2")

    with pytest.raises(LookupError):
        load_project_state(USER_B, PROJECT_A, dsn)
    with pytest.raises(psycopg.Error):
        append_message(USER_B, PROJECT_A, "cross-workspace", dsn)
    print("B03: cross-workspace read and write denied under RLS")


def test_b03_integrity_hardening(b03_pg):
    dsn = b03_pg["dsn"]
    for files in (
        {"C:/app/main.py": "x"},
        {"//server/share/main.py": "x"},
        {"a.txt": "x", "a.txt/b.py": "y"},
    ):
        with pytest.raises(ValueError):
            save_sources(USER_A, PROJECT_A, files, 90, dsn)

    snapshot = create_snapshot(USER_A, PROJECT_A, "b03-integrity", dsn)
    with psycopg.connect(b03_pg["owner_dsn"]) as conn:
        conn.execute(
            "UPDATE workspace.project_snapshots "
            "SET manifest = jsonb_set(manifest, '{0,sha256}', to_jsonb(repeat('0', 64))) "
            "WHERE id = %s",
            (snapshot["id"],),
        )
    with pytest.raises(ValueError, match="integrity"):
        restore_project(USER_A, PROJECT_A, CaptureAdapter(), snapshot["id"], dsn)

    other = create_snapshot(USER_A, PROJECT_A, "b03-integrity-other", dsn)
    build_id = "eeeeeeee-5000-0000-0000-000000000002"
    with psycopg.connect(b03_pg["owner_dsn"]) as conn:
        conn.execute("DELETE FROM build.builds WHERE id = %s", (build_id,))
        conn.execute(
            "INSERT INTO build.builds (id, project_id, status) VALUES (%s, %s, 'pending')",
            (build_id, PROJECT_A),
        )
    link_build(USER_A, build_id, snapshot["id"], dsn)
    with pytest.raises((LookupError, psycopg.Error)):
        link_build(USER_A, build_id, other["id"], dsn)
    with pytest.raises(psycopg.Error):
        with runtime_session(USER_A, dsn) as conn:
            conn.execute(
                "UPDATE build.builds SET source_snapshot_id = %s WHERE id = %s",
                (other["id"], build_id),
            )
    with pytest.raises(psycopg.Error):
        with runtime_session(USER_A, dsn) as conn:
            conn.execute(
                "UPDATE build.builds SET source_snapshot_id = NULL WHERE id = %s", (build_id,)
            )
    print("B03.1: tampered hash, provenance rewrite and unsafe paths rejected")


def test_b03_plan_revision_concurrency(b03_pg):
    dsn = b03_pg["dsn"]
    before = approve_plan(USER_A, PROJECT_A, {"step": "before"}, dsn)["revision"]

    def submit(index):
        return approve_plan(USER_A, PROJECT_A, {"step": index}, dsn)["revision"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        revisions = list(pool.map(submit, range(12)))
    assert sorted(revisions) == list(range(before + 1, before + 13))
    print(f"B03.1: 12 concurrent approvals allocated revisions {before + 1}-{before + 12}")


def test_b03_authorization_hardening(b03_pg):
    dsn = b03_pg["dsn"]
    with pytest.raises(psycopg.Error):
        with runtime_session(USER_B, dsn) as conn:
            conn.execute(
                "INSERT INTO orchestration.project_messages "
                "(project_id, user_id, role, content) VALUES (%s, %s, 'user', 'impersonation')",
                (PROJECT_A, USER_A),
            )
    with runtime_session(USER_A, dsn) as conn:
        for table in ("orchestration.project_messages", "orchestration.project_plans",
                      "workspace.project_snapshots"):
            assert conn.execute(
                "SELECT has_table_privilege(current_user, %s, 'UPDATE')", (table,)
            ).fetchone()[0] is False
            assert conn.execute(
                "SELECT has_table_privilege(current_user, %s, 'DELETE')", (table,)
            ).fetchone()[0] is False
    with psycopg.connect(b03_pg["owner_dsn"]) as conn:
        for table in ("orchestration.project_messages", "orchestration.project_plans",
                      "workspace.project_snapshots"):
            assert conn.execute(
                "SELECT has_table_privilege('site_studio_readonly', %s, 'SELECT')", (table,)
            ).fetchone()[0] is True
            assert conn.execute(
                "SELECT has_table_privilege('site_studio_readonly', %s, 'INSERT')", (table,)
            ).fetchone()[0] is False
            assert conn.execute(
                "SELECT has_table_privilege('site_studio_worker', %s, 'SELECT')", (table,)
            ).fetchone()[0] is False
    print("B03.1: impersonation denied; append-only and role grants verified")
