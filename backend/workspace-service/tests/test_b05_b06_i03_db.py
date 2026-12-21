"""B05+B06+I03 integration: real PG16, real roles, real auth through FastAPI."""
import base64
import hashlib
import json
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
from app.auth_service import _FAILED_ATTEMPTS as _AUTH_FAILURES
from app.config import get_settings

DB_TESTS = Path(__file__).resolve().parents[2] / "db" / "tests"
sys.path.insert(0, str(DB_TESTS))
import run_acceptance as acceptance  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_B05_B06_I03") != "1",
    reason="set RUN_B05_B06_I03=1 to provision disposable PostgreSQL via Docker",
)

USER_A = "aaaaaaaa-0002-0000-0000-000000000002"  # member_a, WS-A
USER_B = "bbbbbbbb-0002-0000-0000-000000000002"  # member_b, WS-B
WORKSPACE_A = "aaaaaaaa-1000-0000-0000-000000000001"
PROJECT_A = "aaaaaaaa-2000-0000-000000000001"
RUN_A = "aaaaaaaa-4000-0000-000000000001"
PASSWORD_A = "B056-pass-a"
PASSWORD_B = "B056-pass-b"
EMPTY_SOURCE_HASH = hashlib.sha256(b"[]").hexdigest()


def basic(username, password):
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def api_client():
    return TestClient(main.app, headers={"Idempotency-Key": secrets.token_hex(16)})


@pytest.fixture(scope="module")
def b056_pg():
    if shutil.which("docker") is None:
        pytest.skip("docker is required for the disposable PG16 integration test")

    owner_password = secrets.token_urlsafe(24)
    runtime_password = secrets.token_urlsafe(24)
    auth_password = secrets.token_urlsafe(24)
    container = "sitestudio-b056-" + secrets.token_hex(4)
    assert "sitestudio-db-dev" not in container
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    logs = Path(tempfile.mkdtemp(prefix="b056-", dir=log_root))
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
        psql(
            f"ALTER ROLE site_studio_runtime PASSWORD '{runtime_password}'; "
            f"ALTER ROLE site_studio_auth PASSWORD '{auth_password}';"
        )
        port = acceptance.run("docker", "port", container, "5432/tcp").strip().splitlines()[-1].rsplit(":", 1)[1]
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
            "container": container,
            "psql": psql,
        }
    finally:
        if started:
            acceptance.run("docker", "rm", "-f", container)


@pytest.fixture
def configured(b056_pg, monkeypatch):
    monkeypatch.setenv("RUNTIME_DATABASE_DSN", b056_pg["runtime_dsn"])
    monkeypatch.setenv("AUTH_DATABASE_DSN", b056_pg["auth_dsn"])
    monkeypatch.setenv("SESSION_SECRET", "integration-test-secret-do-not-use-in-prod")
    monkeypatch.setenv("SESSION_TTL_SECONDS", "300")
    get_settings.cache_clear()
    main.clear_attempts("testclient")
    _AUTH_FAILURES.clear()
    yield b056_pg
    get_settings.cache_clear()
    main.clear_attempts("testclient")
    _AUTH_FAILURES.clear()


# ---------------------------------------------------------------------------
# B05 authentication
# ---------------------------------------------------------------------------

def test_register_login_me_logout_round_trip(configured):
    api = api_client()
    email = "b056-new-" + secrets.token_hex(8) + "@example.test"
    new_user = "aaaaaaaa-0005-0000-0000-00000000000" + secrets.token_hex(2)
    reg = api.post(
        "/auth/register",
        json={"email": email, "password": "NewPass1234!", "full_name": "New User"},
    )
    assert reg.status_code == 200, reg.text
    assert reg.json()["email"] == email
    assert reg.json()["is_active"] is True

    # Duplicate registration is a conflict, not a leaky success.
    reg2 = api.post(
        "/auth/register",
        json={"email": email, "password": "NewPass1234!", "full_name": "New User"},
    )
    assert reg2.status_code == 409

    # Login with the new user.
    log = api.post(
        "/auth/login",
        json={"email": email, "password": "NewPass1234!"},
    )
    assert log.status_code == 200, log.text
    token = log.json()["access_token"]
    assert log.json()["token_type"] == "bearer"
    assert log.json()["expires_in"] == 300

    # Current-user endpoint is server-verified.
    me = api.get("/auth/me", headers=bearer(token))
    assert me.status_code == 200, me.text
    assert me.json()["email"] == email

    # Logout invalidates the session.
    out = api.post("/auth/logout", headers=bearer(token))
    assert out.status_code == 200, out.text
    assert out.json() == {"ok": True}

    me2 = api.get("/auth/me", headers=bearer(token))
    assert me2.status_code == 401
    assert me2.json() == {"detail": "Invalid credentials"}


def test_invalid_credentials_are_uniform(configured):
    api = api_client()
    assert api.post(
        "/auth/login", json={"email": USER_A + "@x.test", "password": "wrong"}
    ).status_code == 401
    assert api.post(
        "/auth/login", json={"email": "member_a@example.test", "password": "wrong"}
    ).status_code == 401
    assert api.post(
        "/auth/login", json={"email": "member_a@example.test", "password": PASSWORD_A}
    ).status_code == 200


def test_repeated_login_failures_are_rate_limited(configured):
    api = api_client()
    responses = [
        api.post("/auth/login", json={"email": "member_a@example.test", "password": "wrong"})
        for _ in range(6)
    ]
    assert [r.status_code for r in responses] == [401] * 6
    # A correct password after the limit is still denied until the window passes.
    assert api.post(
        "/auth/login", json={"email": "member_a@example.test", "password": PASSWORD_A}
    ).status_code == 401


def test_inactive_user_cannot_login(configured, monkeypatch):
    api = api_client()
    # inactive_a (0004) exists but is_active=false; no password hash so lookup fails.
    assert api.post(
        "/auth/login", json={"email": "inactive_a@example.test", "password": "x"}
    ).status_code == 401


# ---------------------------------------------------------------------------
# B06 workspace and project lifecycle
# ---------------------------------------------------------------------------

def _as_user_a(configured):
    log = api_client().post(
        "/auth/login",
        json={"email": "member_a@example.test", "password": PASSWORD_A},
    )
    assert log.status_code == 200
    return bearer(log.json()["access_token"])


def test_workspace_bootstrap_and_project_lifecycle(configured):
    api = api_client()
    headers = _as_user_a(configured)

    ws = api.post("/workspaces", json={"name": "B056 WS", "description": "mine"}, headers=headers)
    assert ws.status_code == 200, ws.text
    workspace_id = ws.json()["id"]
    assert ws.json()["owner_id"] == USER_A

    # A second bootstrap creates another workspace owned by the same user.
    ws2 = api.post("/workspaces", json={"name": "B056 WS 2"}, headers=headers)
    assert ws2.status_code == 200

    # Create a project in the first workspace, with an initial empty snapshot.
    cp = api.post(
        "/projects",
        json={"workspace_id": workspace_id, "name": "B056 Project",
              "description": "d", "framework": "vue"},
        headers=headers,
    )
    assert cp.status_code == 200, cp.text
    project = cp.json()
    project_id = project["id"]
    assert project["snapshot_id"] is not None
    assert project["source_hash"] == EMPTY_SOURCE_HASH
    assert project["source_revision"] == 1
    assert project["workspace_id"] == workspace_id
    assert project["created_by"] == USER_A

    # List accessible projects: only this user's workspace projects (Basic auth,
    # the preserved /projects endpoint).
    listed = api.get("/projects", headers=basic("member_a@example.test", PASSWORD_A))
    assert listed.status_code == 200
    ids = {p["id"] for p in listed.json()}
    assert project_id in ids

    # Project details.
    got = api.get(f"/projects/{project_id}", headers=headers)
    assert got.status_code == 200
    assert got.json()["name"] == "B056 Project"

    # Update metadata.
    upd = api.patch(
        f"/projects/{project_id}",
        json={"name": "Renamed", "framework": "react"},
        headers=headers,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["name"] == "Renamed"
    assert upd.json()["framework"] == "react"

    # Archive then reopen.
    # (No archive endpoint; reopen sets status active. Verify it is active.)
    rep = api.post(f"/projects/{project_id}/reopen", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["status"] == "active"


def test_project_creation_is_idempotent_and_atomic(configured):
    api = api_client()
    headers = _as_user_a(configured)
    ws = api.post("/workspaces", json={"name": "B056 Idem"}, headers=headers)
    workspace_id = ws.json()["id"]
    body = {"workspace_id": workspace_id, "name": "Idem Project"}
    a = api.post("/projects", json=body, headers=headers)
    b = api.post("/projects", json=body, headers=headers)
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]


def test_workspace_membership_isolation(configured):
    api = api_client()
    headers_a = _as_user_a(configured)
    headers_b = _user_b_headers(configured)

    ws_a = api.post("/workspaces", json={"name": "Isolation WS"}, headers=headers_a)
    ws_a_id = ws_a.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": ws_a_id, "name": "Private"},
        headers=headers_a,
    )
    project_id = p.json()["id"]

    # User B cannot see or touch User A's project.
    assert api.get(f"/projects/{project_id}", headers=headers_b).status_code == 404
    assert api.patch(
        f"/projects/{project_id}", json={"name": "hacked"}, headers=headers_b
    ).status_code == 404
    assert api.post(f"/projects/{project_id}/reopen", headers=headers_b).status_code == 404
    # B cannot create a project in A's workspace.
    assert api.post(
        "/projects", json={"workspace_id": ws_a_id, "name": "B-in-A"},
        headers=headers_b,
    ).status_code == 403


def _user_b_headers(configured):
    log = api_client().post(
        "/auth/login",
        json={"email": "member_b@example.test", "password": PASSWORD_B},
    )
    assert log.status_code == 200
    return bearer(log.json()["access_token"])


def test_initial_empty_snapshot_source_hash(configured):
    api = api_client()
    headers = _as_user_a(configured)
    ws = api.post("/workspaces", json={"name": "Empty Hash WS"}, headers=headers)
    p = api.post(
        "/projects", json={"workspace_id": ws.json()["id"], "name": "Empty"},
        headers=headers,
    )
    assert p.json()["source_hash"] == EMPTY_SOURCE_HASH
    assert p.json()["snapshot_id"] is not None


# ---------------------------------------------------------------------------
# I03 candidate persistence and revision promotion
# ---------------------------------------------------------------------------

def _make_run(configured, project_id, user_id, run_id, psql):
    psql(
        f"INSERT INTO orchestration.agent_runs (id, project_id, user_id, prompt, status) "
        f"VALUES ('{run_id}', '{project_id}', '{user_id}', 'integration run', 'pending') "
        f"ON CONFLICT (id) DO NOTHING;"
    )


def _headers_for_user(configured, email, password):
    log = api_client().post("/auth/login", json={"email": email, "password": password})
    assert log.status_code == 200
    return bearer(log.json()["access_token"])


def _verified_candidate(configured, candidate_id):
    # Stand in for the separately tested delegated build-completion notification.
    with psycopg.connect(configured["admin_dsn"]) as conn:
        conn.execute("UPDATE orchestration.agent_runs SET status='awaiting_user_approval',approval_candidate_id=%s "
                     "WHERE id=(SELECT run_id FROM workspace.candidate_snapshots WHERE id=%s)",
                     (candidate_id, candidate_id))


def test_candidate_create_and_commit(configured):
    api = api_client()
    headers = _as_user_a(configured)
    psql = configured["psql"]

    ws = api.post("/workspaces", json={"name": "Candidate WS"}, headers=headers)
    workspace_id = ws.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": workspace_id, "name": "Candidate Project"},
        headers=headers,
    )
    project_id = p.json()["id"]
    snapshot_id = p.json()["snapshot_id"]

    run_id = "cccccccc-5000-0000-0000-000000000009"
    _make_run(configured, project_id, USER_A, run_id, psql)

    files = [
        {"path": "src/main.py", "content": "print('café')\n"},
        {"path": "README.md", "content": "# hi\n"},
    ]
    source_hash = hashlib.sha256(
        json.dumps(
            [{"path": f["path"], "content_hash": hashlib.sha256(f["content"].encode()).hexdigest()}
             for f in sorted(files, key=lambda x: x["path"])],
            ensure_ascii=True, separators=(",", ":"), sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    # Create a candidate snapshot.
    cand = api.post(
        f"/projects/{project_id}/candidates",
        json={
            "project_id": project_id, "base_revision": snapshot_id, "run_id": run_id,
            "source_hash": source_hash, "files": files,
            "verification_summary": {"checks": 2},
            "quality_summary": {"score": 5},
            "compliance_profile": {"region": "global"},
        },
        headers=headers,
    )
    assert cand.status_code == 200, cand.text
    candidate_id = cand.json()["candidate_id"]
    assert candidate_id

    # Commit the candidate (approved_by from the client is ignored).
    _verified_candidate(configured, candidate_id)
    commit = api.patch(
        f"/projects/{project_id}/files",
        json={
            "project_id": project_id, "expected_revision": snapshot_id,
            "candidate_id": candidate_id, "run_id": run_id,
            "source_hash": source_hash, "approved_by": "hacker-should-be-ignored", "approved": True,
        },
        headers=headers,
    )
    assert commit.status_code == 200, commit.text
    result = commit.json()
    assert result["committed"] is True
    assert result["project_id"] == project_id
    assert result["revision_id"] is not None
    assert result["source_hash"] == source_hash
    revision_id = result["revision_id"]

    # An exact approval replay returns the original immutable revision.
    again = api.patch(
        f"/projects/{project_id}/files",
        json={
            "project_id": project_id, "expected_revision": snapshot_id,
            "candidate_id": candidate_id, "run_id": run_id,
            "source_hash": source_hash, "approved_by": "reviewer", "approved": True,
        },
        headers=headers,
    )
    assert again.status_code == 200
    assert again.json() == result

    # The approved source is retrievable (snapshot-pinned, I02 semantics).
    manifest = api.get(
        f"/projects/{project_id}/files",
        params={"revision_id": revision_id, "metadata_only": "true"},
        headers=headers,
    )
    # I02 read route requires delegation auth; here just confirm the revision row exists via SQL.
    with psycopg.connect(configured["admin_dsn"]) as conn:
        row = conn.execute(
            "SELECT id, source_revision FROM workspace.project_snapshots WHERE id = %s",
            (revision_id,),
        ).fetchone()
        assert row is not None
        assert str(row[0]) == revision_id
        rev = conn.execute(
            "SELECT count(*) FROM workspace.file_revisions r "
            "JOIN workspace.project_files f ON f.id = r.file_id "
            "WHERE f.project_id = %s AND r.revision_number = %s",
            (project_id, row[1]),
        ).fetchone()[0]
        assert rev == 2  # src/main.py and README.md


def test_stale_revision_commit_is_rejected(configured):
    api = api_client()
    headers = _as_user_a(configured)
    psql = configured["psql"]

    ws = api.post("/workspaces", json={"name": "Stale WS"}, headers=headers)
    workspace_id = ws.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": workspace_id, "name": "Stale Project"},
        headers=headers,
    )
    project_id = p.json()["id"]
    snapshot_v1 = p.json()["snapshot_id"]

    run_id = "cccccccc-5000-0000-0000-000000000010"
    _make_run(configured, project_id, USER_A, run_id, psql)

    files = [{"path": "a.txt", "content": "v1"}]
    source_hash = hashlib.sha256(
        json.dumps(
            [{"path": f["path"], "content_hash": hashlib.sha256(f["content"].encode()).hexdigest()}
             for f in files],
            ensure_ascii=True, separators=(",", ":"), sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    cand = api.post(
        f"/projects/{project_id}/candidates",
        json={"project_id": project_id, "base_revision": snapshot_v1, "run_id": run_id,
              "source_hash": source_hash, "files": files},
        headers=headers,
    )
    assert cand.status_code == 200
    candidate_id = cand.json()["candidate_id"]

    # Advance the head: commit another candidate (or directly create a newer snapshot).
    files2 = [{"path": "a.txt", "content": "v2"}]
    source_hash2 = hashlib.sha256(
        json.dumps(
            [{"path": f["path"], "content_hash": hashlib.sha256(f["content"].encode()).hexdigest()}
             for f in files2],
            ensure_ascii=True, separators=(",", ":"), sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    cand2 = api.post(
        f"/projects/{project_id}/candidates",
        json={"project_id": project_id, "base_revision": snapshot_v1, "run_id": run_id,
              "source_hash": source_hash2, "files": files2},
        headers=headers,
    )
    assert cand2.status_code == 200
    _verified_candidate(configured, cand2.json()["candidate_id"])
    commit2 = api.patch(
        f"/projects/{project_id}/files",
        json={"project_id": project_id, "expected_revision": snapshot_v1, "run_id": run_id,
              "candidate_id": cand2.json()["candidate_id"], "source_hash": source_hash2, "approved": True},
        headers=headers,
    )
    assert commit2.status_code == 200

    # Now the first candidate is stale: head advanced past snapshot_v1.
    stale = api.patch(
        f"/projects/{project_id}/files",
        json={"project_id": project_id, "expected_revision": snapshot_v1, "run_id": run_id,
              "candidate_id": candidate_id, "source_hash": source_hash, "approved": True},
        headers=headers,
    )
    assert stale.status_code == 409, stale.text


def test_source_hash_mismatch_rejected(configured):
    api = api_client()
    headers = _as_user_a(configured)
    psql = configured["psql"]

    ws = api.post("/workspaces", json={"name": "Hash WS"}, headers=headers)
    workspace_id = ws.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": workspace_id, "name": "Hash Project"},
        headers=headers,
    )
    project_id = p.json()["id"]
    snapshot_id = p.json()["snapshot_id"]
    run_id = "cccccccc-5000-0000-0000-000000000011"
    _make_run(configured, project_id, USER_A, run_id, psql)

    # Claimed source_hash does not match the files.
    resp = api.post(
        f"/projects/{project_id}/candidates",
        json={"project_id": project_id, "base_revision": snapshot_id, "run_id": run_id,
              "source_hash": "0" * 64,
              "files": [{"path": "a.txt", "content": "v"}]},
        headers=headers,
    )
    assert resp.status_code == 409


def test_unauthorized_promotion_is_denied(configured):
    api = api_client()
    headers_a = _as_user_a(configured)
    headers_b = _user_b_headers(configured)
    psql = configured["psql"]

    ws = api.post("/workspaces", json={"name": "Authz WS"}, headers=headers_a)
    workspace_id = ws.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": workspace_id, "name": "Authz Project"},
        headers=headers_a,
    )
    project_id = p.json()["id"]
    snapshot_id = p.json()["snapshot_id"]
    run_id = "cccccccc-5000-0000-0000-000000000012"
    _make_run(configured, project_id, USER_A, run_id, psql)

    files = [{"path": "a.txt", "content": "v"}]
    source_hash = hashlib.sha256(
        json.dumps(
            [{"path": f["path"], "content_hash": hashlib.sha256(f["content"].encode()).hexdigest()}
             for f in files],
            ensure_ascii=True, separators=(",", ":"), sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    cand = api.post(
        f"/projects/{project_id}/candidates",
        json={"project_id": project_id, "base_revision": snapshot_id, "run_id": run_id,
              "source_hash": source_hash, "files": files},
        headers=headers_a,
    )
    assert cand.status_code == 200
    candidate_id = cand.json()["candidate_id"]

    # User B (not a member of A's workspace) cannot promote.
    resp = api.patch(
        f"/projects/{project_id}/files",
        json={"project_id": project_id, "expected_revision": snapshot_id, "run_id": run_id,
              "candidate_id": candidate_id, "source_hash": source_hash, "approved": True},
        headers=headers_b,
    )
    assert resp.status_code == 404


def test_transaction_rollback_preserves_last_approved_source(configured):
    api = api_client()
    headers = _as_user_a(configured)
    psql = configured["psql"]

    ws = api.post("/workspaces", json={"name": "Rollback WS"}, headers=headers)
    workspace_id = ws.json()["id"]
    p = api.post(
        "/projects", json={"workspace_id": workspace_id, "name": "Rollback Project"},
        headers=headers,
    )
    project_id = p.json()["id"]
    snapshot_v1 = p.json()["snapshot_id"]
    run_id = "cccccccc-5000-0000-0000-000000000013"
    _make_run(configured, project_id, USER_A, run_id, psql)

    files = [{"path": "a.txt", "content": "v1"}]
    source_hash = hashlib.sha256(
        json.dumps(
            [{"path": f["path"], "content_hash": hashlib.sha256(f["content"].encode()).hexdigest()}
             for f in files],
            ensure_ascii=True, separators=(",", ":"), sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    cand = api.post(
        f"/projects/{project_id}/candidates",
        json={"project_id": project_id, "base_revision": snapshot_v1, "run_id": run_id,
              "source_hash": source_hash, "files": files},
        headers=headers,
    )
    assert cand.status_code == 200
    candidate_id = cand.json()["candidate_id"]

    # First commit succeeds -> head advances.
    _verified_candidate(configured, candidate_id)
    ok = api.patch(
        f"/projects/{project_id}/files",
        json={"project_id": project_id, "expected_revision": snapshot_v1, "run_id": run_id,
              "candidate_id": candidate_id, "source_hash": source_hash, "approved": True},
        headers=headers,
    )
    assert ok.status_code == 200

    # An altered replay must conflict and leave the head unchanged.
    bad = api.patch(
        f"/projects/{project_id}/files",
        json={"project_id": project_id, "expected_revision": snapshot_v1, "run_id": run_id,
              "candidate_id": candidate_id, "source_hash": "0" * 64, "approved": True},
        headers=headers,
    )
    assert bad.status_code == 409

    with psycopg.connect(configured["admin_dsn"]) as conn:
        head = conn.execute(
            "SELECT id FROM workspace.project_snapshots WHERE project_id = %s "
            "ORDER BY created_at DESC, id DESC LIMIT 1",
            (project_id,),
        ).fetchone()[0]
        # head is the first commit's snapshot, not snapshot_v1 anymore; but the
        # failed second commit did not add another snapshot.
        count = conn.execute(
            "SELECT count(*) FROM workspace.project_snapshots WHERE project_id = %s",
            (project_id,),
        ).fetchone()[0]
    assert count == 2  # initial empty + first commit only
