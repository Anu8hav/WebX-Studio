"""I02 Workspace file-read contracts: auth boundaries and disposable PG16 proof."""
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

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings
from app.contracts import compute_source_hash, compute_source_hash_from_entries
from app.database import runtime_session

# Generate a throwaway test key so no private key material is committed.
_TEST_SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PRIVATE_KEY = _TEST_SIGNING_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode("ascii")
PUBLIC_KEY = _TEST_SIGNING_KEY.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("ascii")

INTERNAL_KEY = secrets.token_urlsafe(32)
ISSUER = "site-studio-workspace"
AUDIENCE = "site-studio-workspace"
SERVICE = "site-studio-agent"
SCOPE = "project.files.read"

USER_A = "aaaaaaaa-0002-0000-0000-000000000002"
USER_B = "bbbbbbbb-0002-0000-0000-000000000002"
WORKSPACE_A = "aaaaaaaa-1000-0000-0000-000000000001"
WORKSPACE_B = "bbbbbbbb-1000-0000-0000-000000000001"
PROJECT_A = "aaaaaaaa-2000-0000-0000-000000000001"
PROJECT_B = "bbbbbbbb-2000-0000-0000-000000000001"
RUN_A = "cccccccc-4000-0000-0000-000000000001"
SNAPSHOT_A = "cccccccc-6000-0000-0000-000000000001"
EMPTY_SNAPSHOT = "eeeeeeee-6000-0000-0000-000000000001"

UNICODE_CONTENT = "print('café 日本語')\n"
EMPTY_CONTENT = ""
README_CONTENT = "# I02\n"
EDITED_CONTENT = "print('updated')\n"
# Produced by AI_Web/app/adapters/models.py::compute_source_hash for these exact files.
EXPECTED_SOURCE_HASH = "507d648279745979ff8d5d714ae6b231d7d4be4cd9ec2f4ddf85aecb50c50474"
EMPTY_SOURCE_HASH = hashlib.sha256(b"[]").hexdigest()

DB_TESTS = Path(__file__).resolve().parents[2] / "db" / "tests"
sys.path.insert(0, str(DB_TESTS))
import run_acceptance as acceptance  # noqa: E402

FILE_SPECS = (
    ("cccccccc-3000-0000-0000-000000000001", "src/unicode.py", UNICODE_CONTENT),
    ("cccccccc-3000-0000-0000-000000000002", "empty.txt", EMPTY_CONTENT),
    ("cccccccc-3000-0000-0000-000000000003", "README.md", README_CONTENT),
)


@pytest.fixture(autouse=True)
def configure_auth(monkeypatch, request):
    if "configured" not in request.fixturenames:
        monkeypatch.setattr("app.delegation_service.validate_persisted_delegation", lambda identity, **kwargs: None)
    monkeypatch.setenv("INTERNAL_SERVICE_KEY", INTERNAL_KEY)
    monkeypatch.setenv("DELEGATION_PUBLIC_KEY", PUBLIC_KEY)
    monkeypatch.setenv("DELEGATION_ISSUER", ISSUER)
    monkeypatch.setenv("DELEGATION_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("DELEGATION_AUTHORIZED_SERVICES", SERVICE)
    monkeypatch.setenv("DELEGATION_READ_SCOPE", SCOPE)
    monkeypatch.setenv("RUNTIME_DATABASE_DSN", "host=127.0.0.1 dbname=i02 user=site_studio_runtime")
    monkeypatch.setenv("AUTH_DATABASE_DSN", "host=127.0.0.1 dbname=i02 user=site_studio_auth")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def sign_token(**overrides) -> str:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": USER_A,
        "user": USER_A,
        "jti": "i02-persisted-test-token",
        "service": SERVICE,
        "scope": SCOPE,
        "project": PROJECT_A,
        "workspace": WORKSPACE_A,
        "run": RUN_A,
        "base_revision": SNAPSHOT_A,
        "iat": now,
        "exp": now + 300,
    }
    for key, value in overrides.items():
        key = {"project_id": "project", "workspace_id": "workspace", "run_id": "run"}.get(key, key)
        if value is None:
            claims.pop(key, None)
        else:
            claims[key] = value
    return jwt.encode(claims, PRIVATE_KEY, algorithm="RS256")


def auth_headers(token: str | None = None, key: str = INTERNAL_KEY) -> dict[str, str]:
    headers = {"X-Internal-Service-Key": key}
    if token is not None:
        headers["X-Delegation"] = token
    return headers


def client() -> TestClient:
    return TestClient(main.app)


def manifest_params(revision: str = SNAPSHOT_A, active_file: str | None = None) -> dict[str, str]:
    params = {"revision_id": revision, "metadata_only": "true"}
    if active_file:
        params["active_file"] = active_file
    return params


def test_source_hash_matches_agent_dto_algorithm():
    files = [
        {"path": "src/unicode.py", "content": UNICODE_CONTENT},
        {"path": "empty.txt", "content": EMPTY_CONTENT},
        {"path": "README.md", "content": README_CONTENT},
    ]
    entries = [
        {"path": item["path"], "sha256": hashlib.sha256(item["content"].encode("utf-8")).hexdigest()}
        for item in files
    ]
    canonical = [
        {"path": item["path"], "content_hash": item["sha256"]}
        for item in sorted(entries, key=lambda entry: entry["path"].strip())
    ]
    agent_hash = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()
    assert agent_hash == EXPECTED_SOURCE_HASH
    assert compute_source_hash(files) == agent_hash
    assert compute_source_hash_from_entries(entries) == agent_hash
    assert compute_source_hash([]) == EMPTY_SOURCE_HASH
    assert compute_source_hash_from_entries([]) == EMPTY_SOURCE_HASH


def test_metadata_only_is_required(monkeypatch):
    monkeypatch.setattr(main, "read_snapshot_manifest", lambda *args, **kwargs: {})
    response = client().get(
        f"/projects/{PROJECT_A}/files",
        params={"revision_id": SNAPSHOT_A},
        headers=auth_headers(sign_token()),
    )
    assert response.status_code == 422


def test_missing_or_invalid_service_credentials_denied(monkeypatch):
    monkeypatch.setattr(main, "read_snapshot_manifest", lambda *args, **kwargs: {"unexpected": True})
    url = f"/projects/{PROJECT_A}/files"
    params = manifest_params()
    token = sign_token()
    assert client().get(url, params=params, headers={"X-Delegation": token}).status_code == 401
    assert client().get(url, params=params, headers=auth_headers(token, "wrong")).status_code == 401
    assert client().get(url, params=params, headers=auth_headers(None)).status_code == 401


def tampered_token() -> str:
    header, payload, signature = sign_token().split(".")
    altered = ("B" if signature[0] != "B" else "C") + signature[1:]
    return f"{header}.{payload}.{altered}"


@pytest.mark.parametrize(
    "token_factory",
    [
        lambda: sign_token(exp=int(time.time()) - 1),
        lambda: sign_token(exp=None),
        tampered_token,
        lambda: sign_token(scope="project.files.write"),
        lambda: sign_token(service="other-service"),
        lambda: sign_token(sub=None),
        lambda: sign_token(run_id=None),
    ],
)
def test_invalid_delegation_denied(monkeypatch, token_factory):
    monkeypatch.setattr(main, "read_snapshot_manifest", lambda *args, **kwargs: {"unexpected": True})
    response = client().get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(),
        headers=auth_headers(token_factory()),
    )
    assert response.status_code == 401


@pytest.mark.parametrize("claim", ["iss", "aud"])
def test_wrong_issuer_or_audience_denied(monkeypatch, claim):
    monkeypatch.setattr(main, "read_snapshot_manifest", lambda *args, **kwargs: {"unexpected": True})
    response = client().get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(),
        headers=auth_headers(sign_token(**{claim: "wrong"})),
    )
    assert response.status_code == 401


def test_forged_identity_headers_are_ignored(monkeypatch):
    captured = {}

    def fake_read(user_id, project_id, revision_id, workspace_id, run_id, base_revision, active_file, dsn, **kwargs):
        captured.update(
            user_id=user_id,
            project_id=project_id,
            revision_id=revision_id,
            workspace_id=workspace_id,
            run_id=run_id,
            base_revision=base_revision,
        )
        return {
            "project_id": project_id,
            "revision_id": revision_id,
            "files": [],
            "active_file": active_file,
            "source_hash": "",
        }

    monkeypatch.setattr(main, "read_snapshot_manifest", fake_read)
    headers = auth_headers(sign_token())
    headers.update(
        {
            "X-User-Id": USER_B,
            "X-Workspace-Id": WORKSPACE_B,
            "X-Is-Platform-Admin": "true",
            "X-Admin": "true",
        }
    )
    response = client().get(
        f"/projects/{PROJECT_A}/files", params=manifest_params(), headers=headers
    )
    assert response.status_code == 200
    assert captured["user_id"] == USER_A
    assert captured["workspace_id"] == WORKSPACE_A
    assert captured["run_id"] == RUN_A


def test_batch_request_size_limit(monkeypatch):
    monkeypatch.setattr(main, "read_snapshot_files", lambda *args, **kwargs: [])
    response = client().post(
        f"/projects/{PROJECT_A}/files/batch",
        content=b"x" * (65 * 1024),
        headers={**auth_headers(sign_token()), "Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_batch_response_size_limit(monkeypatch):
    monkeypatch.setattr(
        main,
        "read_snapshot_files",
        lambda *args, **kwargs: [
            {"path": "large.txt", "content": "\x00" * 70_000, "content_hash": "0" * 64}
        ],
    )
    response = client().post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": SNAPSHOT_A, "paths": ["large.txt"]},
        headers=auth_headers(sign_token()),
    )
    assert response.status_code == 413
    assert response.json() == {"detail": "Response too large"}


@pytest.mark.parametrize(
    "paths",
    [[f"file-{index}.txt" for index in range(26)], ["a" * 241]],
)
def test_batch_path_limits_rejected(monkeypatch, paths):
    monkeypatch.setattr(main, "read_snapshot_files", lambda *args, **kwargs: [])
    response = client().post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": SNAPSHOT_A, "paths": paths},
        headers=auth_headers(sign_token()),
    )
    assert response.status_code == 422


@pytest.fixture(scope="module")
def i02_pg():
    if os.getenv("RUN_I02_PROOF") != "1":
        pytest.skip("set RUN_I02_PROOF=1 to provision disposable PostgreSQL for I02")
    if shutil.which("docker") is None:
        pytest.skip("docker is required for the disposable PG16 I02 proof")

    owner_password = secrets.token_urlsafe(24)
    runtime_password = secrets.token_urlsafe(24)
    auth_password = secrets.token_urlsafe(24)
    container = "sitestudio-i02-" + secrets.token_hex(4)
    assert "sitestudio-db-dev" not in container
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    logs = Path(tempfile.mkdtemp(prefix="i02-", dir=log_root))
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

        manifest = [
            {
                "path": path,
                "revision": 1,
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            }
            for _, path, content in FILE_SPECS
        ]
        with psycopg.connect(admin_dsn) as conn:
            with conn.transaction():
                conn.execute("SET LOCAL app.is_platform_admin = 'true'")
                conn.execute(
                    "DELETE FROM workspace.file_revisions WHERE file_id = ANY(%s)",
                    ([item[0] for item in FILE_SPECS],),
                )
                conn.execute(
                    "DELETE FROM workspace.project_files WHERE id = ANY(%s)",
                    ([item[0] for item in FILE_SPECS],),
                )
                conn.execute(
                    "DELETE FROM workspace.project_snapshots WHERE id = ANY(%s)",
                    ([SNAPSHOT_A, EMPTY_SNAPSHOT],),
                )
                conn.execute("DELETE FROM orchestration.agent_runs WHERE id = %s", (RUN_A,))
                for file_id, path, content in FILE_SPECS:
                    conn.execute(
                        "INSERT INTO workspace.project_files "
                        "(id, project_id, file_path, content) VALUES (%s, %s, %s, %s)",
                        (file_id, PROJECT_A, path, content),
                    )
                    conn.execute(
                        "INSERT INTO workspace.file_revisions "
                        "(file_id, revision_number, content, created_by) VALUES (%s, 1, %s, %s)",
                        (file_id, content, USER_A),
                    )
                conn.execute(
                    "INSERT INTO workspace.project_snapshots "
                    "(id, project_id, label, source_revision, manifest, created_by) "
                    "VALUES (%s, %s, %s, 1, %s::jsonb, %s)",
                    (
                        SNAPSHOT_A,
                        PROJECT_A,
                        "i02-read-contract",
                        json.dumps(manifest, ensure_ascii=False),
                        USER_A,
                    ),
                )
                conn.execute(
                    "INSERT INTO workspace.project_snapshots "
                    "(id, project_id, label, source_revision, manifest, created_by) "
                    "VALUES (%s, %s, %s, 1, '[]'::jsonb, %s)",
                    (EMPTY_SNAPSHOT, PROJECT_A, "i02-empty-snapshot", USER_A),
                )
                conn.execute(
                    "INSERT INTO orchestration.agent_runs (id, project_id, user_id, prompt) "
                    "VALUES (%s, %s, %s, %s)",
                    (RUN_A, PROJECT_A, USER_A, "I02 read contract"),
                )
                # Later source edit: revision 2 must not affect the pinned snapshot.
                conn.execute(
                    "INSERT INTO workspace.file_revisions "
                    "(file_id, revision_number, content, created_by) VALUES (%s, 2, %s, %s)",
                    (FILE_SPECS[0][0], EDITED_CONTENT, USER_A),
                )
                conn.execute(
                    "UPDATE workspace.project_files SET content = %s WHERE id = %s",
                    (EDITED_CONTENT, FILE_SPECS[0][0]),
                )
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
def configured(i02_pg, monkeypatch):
    monkeypatch.setenv("RUNTIME_DATABASE_DSN", i02_pg["runtime_dsn"])
    monkeypatch.setenv("AUTH_DATABASE_DSN", i02_pg["auth_dsn"])
    get_settings.cache_clear()
    with psycopg.connect(i02_pg["admin_dsn"]) as conn:
        conn.execute("UPDATE orchestration.agent_runs SET workspace_id=%s,base_revision_id=%s,authorized_service=%s WHERE id=%s",
                     (WORKSPACE_A, SNAPSHOT_A, SERVICE, RUN_A))
        conn.execute("DELETE FROM orchestration.run_delegation_grants WHERE run_id=%s", (RUN_A,))
        conn.execute("INSERT INTO orchestration.run_delegation_grants "
            "(run_id,project_id,workspace_id,user_id,base_revision_id,service,scope,grant_kind,secret_hash,jti,expires_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,'refresh',%s,'i02-persisted-test-token',now()+interval '1 hour')",
            (RUN_A, PROJECT_A, WORKSPACE_A, USER_A, SNAPSHOT_A, SERVICE, SCOPE, secrets.token_hex(32)))
    yield i02_pg
    get_settings.cache_clear()


def test_disposable_runtime_role_and_rls(configured):
    with runtime_session(USER_A, configured["runtime_dsn"]) as conn:
        assert conn.execute("SELECT session_user").fetchone()[0] == "site_studio_runtime"
        assert conn.execute("SELECT current_setting('row_security')").fetchone()[0] == "on"
        assert str(conn.execute("SELECT app.current_user_id()").fetchone()[0]) == USER_A
        assert conn.execute("SELECT app.is_platform_admin()").fetchone()[0] is False
        assert conn.execute(
            "SELECT 1 FROM workspace.project_snapshots WHERE id = %s", (SNAPSHOT_A,)
        ).fetchone() is not None


def test_authorized_manifest_and_batch_reads(configured):
    api = client()
    token = sign_token()
    headers = auth_headers(token)
    manifest = api.get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(active_file="empty.txt"),
        headers=headers,
    )
    assert manifest.status_code == 200
    body = manifest.json()
    assert body["project_id"] == PROJECT_A
    assert body["revision_id"] == SNAPSHOT_A
    assert body["active_file"] == "empty.txt"
    assert body["source_hash"] == EXPECTED_SOURCE_HASH
    assert {item["path"] for item in body["files"]} == {path for _, path, _ in FILE_SPECS}
    assert all("content" not in item for item in body["files"])
    assert "café" not in manifest.text and "# I02" not in manifest.text
    unicode_entry = next(item for item in body["files"] if item["path"] == "src/unicode.py")
    assert unicode_entry["content_hash"] == hashlib.sha256(UNICODE_CONTENT.encode()).hexdigest()
    assert unicode_entry["size_bytes"] == len(UNICODE_CONTENT.encode("utf-8"))
    assert unicode_entry["language"] == "python"

    batch = api.post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": SNAPSHOT_A, "paths": ["src/unicode.py", "empty.txt"]},
        headers=headers,
    )
    assert batch.status_code == 200
    files = {item["path"]: item for item in batch.json()["files"]}
    assert set(files) == {"src/unicode.py", "empty.txt"}
    assert files["src/unicode.py"]["content"] == UNICODE_CONTENT
    assert files["empty.txt"]["content"] == EMPTY_CONTENT
    assert files["empty.txt"]["content_hash"] == hashlib.sha256(b"").hexdigest()


def test_empty_snapshot_returns_empty_manifest_and_source_hash(configured):
    with psycopg.connect(configured["admin_dsn"]) as conn:
        conn.execute("UPDATE orchestration.agent_runs SET base_revision_id=%s WHERE id=%s", (EMPTY_SNAPSHOT, RUN_A))
        conn.execute("UPDATE orchestration.run_delegation_grants SET base_revision_id=%s WHERE run_id=%s", (EMPTY_SNAPSHOT, RUN_A))
    api = client()
    headers = auth_headers(sign_token(base_revision=EMPTY_SNAPSHOT))
    response = api.get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(EMPTY_SNAPSHOT),
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json() == {
        "project_id": PROJECT_A,
        "revision_id": EMPTY_SNAPSHOT,
        "files": [],
        "active_file": None,
        "source_hash": EMPTY_SOURCE_HASH,
    }
    batch = api.post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": EMPTY_SNAPSHOT, "paths": ["src/unicode.py"]},
        headers=headers,
    )
    assert batch.status_code == 404


def test_repeated_reads_and_pinned_snapshot_after_later_edit(configured):
    api = client()
    headers = auth_headers(sign_token())
    for _ in range(2):
        response = api.post(
            f"/projects/{PROJECT_A}/files/batch",
            json={"revision_id": SNAPSHOT_A, "paths": ["src/unicode.py"]},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["files"][0]["content"] == UNICODE_CONTENT
    with psycopg.connect(configured["admin_dsn"]) as conn:
        current = conn.execute(
            "SELECT content FROM workspace.project_files WHERE id = %s", (FILE_SPECS[0][0],)
        ).fetchone()[0]
    assert current == EDITED_CONTENT
    assert current != UNICODE_CONTENT


@pytest.mark.parametrize(
    "overrides,revision",
    [
        ({"project_id": PROJECT_B}, SNAPSHOT_A),
        ({"workspace_id": WORKSPACE_B}, SNAPSHOT_A),
        ({"run_id": "dddddddd-4000-0000-0000-000000000001"}, SNAPSHOT_A),
        ({"base_revision": "dddddddd-6000-0000-0000-000000000001"}, SNAPSHOT_A),
        ({"sub": USER_B, "workspace_id": WORKSPACE_B}, SNAPSHOT_A),
    ],
)
def test_binding_and_cross_workspace_mismatch_denied(configured, overrides, revision):
    response = client().get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(revision),
        headers=auth_headers(sign_token(**overrides)),
    )
    assert response.status_code in {401, 404}


def test_missing_project_snapshot_and_file_denied(configured):
    api = client()
    missing_project = "dddddddd-2000-0000-0000-000000000001"
    response = api.get(
        f"/projects/{missing_project}/files",
        params=manifest_params(SNAPSHOT_A),
        headers=auth_headers(sign_token(project_id=missing_project, base_revision=SNAPSHOT_A)),
    )
    assert response.status_code == 401

    missing_snapshot = "dddddddd-6000-0000-0000-000000000001"
    response = api.get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(missing_snapshot),
        headers=auth_headers(sign_token(base_revision=missing_snapshot)),
    )
    assert response.status_code == 401

    response = api.post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": SNAPSHOT_A, "paths": ["missing.txt"]},
        headers=auth_headers(sign_token()),
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "paths",
    [
        ["../secret.txt"],
        ["C:/secret.txt"],
        ["//server/share/file.txt"],
        ["src/unicode.py", "src/unicode.py"],
        ["README.md", "README.md/x.py"],
    ],
)
def test_unsafe_duplicate_and_conflicting_paths_rejected(configured, paths):
    response = client().post(
        f"/projects/{PROJECT_A}/files/batch",
        json={"revision_id": SNAPSHOT_A, "paths": paths},
        headers=auth_headers(sign_token()),
    )
    assert response.status_code == 422


def test_membership_revocation_after_token_issuance_denied(configured):
    token = sign_token()
    api = client()
    assert api.get(
        f"/projects/{PROJECT_A}/files",
        params=manifest_params(),
        headers=auth_headers(token),
    ).status_code == 200
    with psycopg.connect(configured["admin_dsn"]) as conn:
        member = conn.execute(
            "SELECT id, role FROM workspace.workspace_members "
            "WHERE workspace_id = %s AND user_id = %s",
            (WORKSPACE_A, USER_A),
        ).fetchone()
        conn.execute("DELETE FROM workspace.workspace_members WHERE id = %s", (member[0],))
    try:
        response = api.get(
            f"/projects/{PROJECT_A}/files",
            params=manifest_params(),
            headers=auth_headers(token),
        )
        assert response.status_code == 401
    finally:
        with psycopg.connect(configured["admin_dsn"]) as conn:
            conn.execute(
                "INSERT INTO workspace.workspace_members (id, workspace_id, user_id, role) "
                "VALUES (%s, %s, %s, %s)",
                (member[0], WORKSPACE_A, USER_A, member[1]),
            )


def test_hash_mismatch_has_no_partial_batch(configured):
    api = client()
    headers = auth_headers(sign_token())
    with psycopg.connect(configured["admin_dsn"]) as conn:
        conn.execute(
            "UPDATE workspace.file_revisions SET content = %s "
            "WHERE file_id = %s AND revision_number = 1",
            ("corrupted", FILE_SPECS[0][0]),
        )
    try:
        response = api.post(
            f"/projects/{PROJECT_A}/files/batch",
            json={"revision_id": SNAPSHOT_A, "paths": ["empty.txt", "src/unicode.py"]},
            headers=headers,
        )
        assert response.status_code == 500
        assert "files" not in response.json()
        assert "corrupted" not in response.text
    finally:
        with psycopg.connect(configured["admin_dsn"]) as conn:
            conn.execute(
                "UPDATE workspace.file_revisions SET content = %s "
                "WHERE file_id = %s AND revision_number = 1",
                (UNICODE_CONTENT, FILE_SPECS[0][0]),
            )
