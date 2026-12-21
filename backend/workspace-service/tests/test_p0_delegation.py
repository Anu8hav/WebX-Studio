"""P0 acceptance against a fresh disposable PG16 with real runtime RLS."""
import os
import secrets
import time
from uuid import uuid4

import jwt
import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings
from app.contracts import compute_source_hash
from app.database import plain_session, runtime_session
from app.delegation_service import create_run_for_delegation
from test_b05_b06_i03_db import b056_pg, USER_A, USER_B, PASSWORD_A
from test_integration_contracts import PRIVATE_KEY, PUBLIC_KEY

pytestmark = pytest.mark.skipif(os.getenv("RUN_P0") != "1", reason="RUN_P0=1 provisions disposable PG16")


@pytest.fixture
def case(b056_pg, monkeypatch):
    for key, value in {
        "RUNTIME_DATABASE_DSN": b056_pg["runtime_dsn"], "AUTH_DATABASE_DSN": b056_pg["auth_dsn"],
        "SESSION_SECRET": secrets.token_urlsafe(48), "INTERNAL_SERVICE_KEY": "p0-service-test-key",
        "DELEGATION_PRIVATE_KEY": PRIVATE_KEY, "DELEGATION_PUBLIC_KEY": PUBLIC_KEY,
        "AGENT_SERVICE_URL": "http://agent.invalid",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    captured = {}

    def unavailable(*args):
        raise HTTPException(503, "Mock agent unavailable")

    monkeypatch.setattr(main.integration, "agent", unavailable)
    monkeypatch.setattr(main, "_dispatch_run", lambda ctx, secret, prompt: captured.update(ctx=ctx, secret=secret))
    monkeypatch.setattr(main, "_notify_agent_approval", lambda run_id: captured.update(notified=run_id))
    api = TestClient(main.app)
    with psycopg.connect(b056_pg["admin_dsn"]) as conn:
        email = conn.execute("SELECT email FROM workspace.users WHERE id=%s", (USER_A,)).fetchone()[0]
    login = api.post("/auth/login", json={"email": email, "password": PASSWORD_A})
    assert login.status_code == 200, login.text
    user = {"Idempotency-Key": str(uuid4()), "Authorization": "Bearer " + login.json()["access_token"]}
    ws = api.post("/workspaces", headers=user, json={"name": "P0 acceptance"}).json()["id"]
    project = api.post("/projects", headers=user, json={"workspace_id": ws, "name": "P0"}).json()
    created = api.post(f"/projects/{project['id']}/runs", headers=user, json={"prompt": "Build an accessible item manager"})
    assert created.status_code == 202, created.text
    assert "secret" not in created.text and "grant" not in created.text and "token" not in created.text
    ctx = captured["ctx"]
    service = {"X-Internal-Service-Key": "p0-service-test-key"}
    request = {"run_id": ctx["run_id"], "run_authorization_grant": captured["secret"]}
    issued = api.post("/internal/delegations/issue", headers=service, json=request)
    assert issued.status_code == 200, issued.text
    token = issued.json()
    yield dict(api=api, user=user, service=service, request=request, token=token, ctx=ctx,
               db=b056_pg, project=project, captured=captured)
    get_settings.cache_clear()


def headers(c, token=None):
    return c["service"] | {"X-Delegation": token or c["token"]["token"]}


def read(c, token=None, project=None):
    return c["api"].get(f"/projects/{project or c['ctx']['project_id']}/files",
        params={"metadata_only": "true", "revision_id": c["ctx"]["base_revision"]}, headers=headers(c, token))


def test_authorized_issue_and_read(case):
    c = case
    assert read(c).status_code == 200
    claims = jwt.decode(c["token"]["token"], PUBLIC_KEY, algorithms=["RS256"],
                        audience=get_settings().delegation_audience, issuer=get_settings().delegation_issuer)
    assert claims["sub"] == USER_A
    assert claims["exp"] - claims["iat"] == 300
    assert set(claims["scope"].split()) == {"project.files.read", "project.candidates.write"}
    assert claims["run"] == c["ctx"]["run_id"]
    with plain_session(c["db"]["runtime_dsn"]) as conn:
        assert conn.execute("SELECT count(*) FROM orchestration.run_delegation_grants").fetchone()[0] == 0
        assert conn.execute("SELECT app.delegation_subject(%s,%s,%s)",
            (c["ctx"]["run_id"], "0" * 64, "site-studio-agent")).fetchone()[0] is None
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        assert not any(conn.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname='site_studio_runtime'").fetchone())


@pytest.mark.parametrize("key", [None, "incorrect"])
def test_missing_incorrect_service_and_known_run_impersonation(case, key):
    c = case
    service = {} if key is None else {"X-Internal-Service-Key": key}
    assert c["api"].post("/internal/delegations/issue", headers=service, json=c["request"]).status_code == 401
    request = c["request"] | {"run_authorization_grant": secrets.token_urlsafe(32)}
    assert c["api"].post("/internal/delegations/issue", headers=c["service"], json=request).status_code == 401


@pytest.mark.parametrize("change", [
    {"exp": 1}, {"iss": "other"}, {"aud": "other"}, {"scope": "project.revisions.commit"},
    {"scope": "project.candidates.write"}, {"project": str(uuid4())}, {"workspace": str(uuid4())},
    {"sub": USER_B, "user": USER_B}, {"jti": str(uuid4())}, {"service": "other-agent"}, {"iat": None},
])
def test_invalid_claims_and_persisted_bindings(case, change):
    c = case
    claims = jwt.decode(c["token"]["token"], options={"verify_signature": False})
    claims.update(change)
    if claims.get("iat") is None:
        claims.pop("iat", None)
    forged = jwt.encode(claims, PRIVATE_KEY, algorithm="RS256")
    assert read(c, forged).status_code == 401


def test_signature_mixed_credentials_and_cross_project(case):
    c = case
    from cryptography.hazmat.primitives.asymmetric import rsa
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.decode(c["token"]["token"], options={"verify_signature": False})
    assert read(c, jwt.encode(claims, other, algorithm="RS256")).status_code == 401
    parts = c["token"]["token"].split(".")
    parts[2] = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
    assert read(c, ".".join(parts)).status_code == 401
    assert read(c, project=str(uuid4())).status_code in {401, 404}
    response = c["api"].get(f"/projects/{c['ctx']['project_id']}/files",
        params={"metadata_only": "true", "revision_id": c["ctx"]["base_revision"]},
        headers=headers(c) | c["user"])
    assert response.status_code == 401
    with pytest.raises(HTTPException):
        create_run_for_delegation(user_id=USER_B, project_id=c["ctx"]["project_id"], prompt="Cross tenant denied",
                                 settings=get_settings(), dsn=c["db"]["runtime_dsn"])


def test_renewal_rotation_scope_and_expired_token(case):
    c = case
    request = {"run_id": c["ctx"]["run_id"], "refresh_token": c["token"]["refresh_token"]}
    expired = request | {"refresh_token": c["token"]["token"]}
    assert c["api"].post("/internal/delegations/renew", headers=c["service"], json=expired).status_code in {401, 422}
    assert c["api"].post("/internal/delegations/renew", json=request).status_code == 401
    renewed = c["api"].post("/internal/delegations/renew", headers=c["service"], json=request)
    assert renewed.status_code == 200, renewed.text
    assert c["api"].post("/internal/delegations/renew", headers=c["service"], json=request).status_code == 401
    narrow = request | {"refresh_token": renewed.json()["refresh_token"], "scope": "project.files.read"}
    result = c["api"].post("/internal/delegations/renew", headers=c["service"], json=narrow)
    assert result.status_code == 200
    escalate = {"run_id": request["run_id"], "refresh_token": result.json()["refresh_token"]}
    assert c["api"].post("/internal/delegations/renew", headers=c["service"], json=escalate).status_code == 401


@pytest.mark.parametrize("state", ["cancelled", "completed", "failed"])
def test_terminal_run_renewal_rejected(case, state):
    c = case
    with runtime_session(USER_A, c["db"]["runtime_dsn"]) as conn:
        conn.execute("UPDATE orchestration.agent_runs SET status=%s WHERE id=%s", (state, c["ctx"]["run_id"]))
    assert read(c).status_code == 401
    response = c["api"].post("/internal/delegations/renew", headers=c["service"], json={
        "run_id": c["ctx"]["run_id"], "refresh_token": c["token"]["refresh_token"]})
    assert response.status_code in {401, 409}


def test_membership_revocation_and_grant_revocation(case):
    c = case
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        conn.execute("UPDATE orchestration.run_delegation_grants SET revoked_at=now() WHERE run_id=%s",
                     (c["ctx"]["run_id"],))
    assert read(c).status_code == 401
    # USER_A is owner of this test workspace; deactivate the account to recheck current membership access.
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        conn.execute("UPDATE workspace.users SET is_active=false WHERE id=%s", (USER_A,))
    try:
        assert read(c).status_code == 401
        assert c["api"].post("/internal/delegations/renew", headers=c["service"], json={
            "run_id": c["ctx"]["run_id"], "refresh_token": c["token"]["refresh_token"]}).status_code == 401
    finally:
        with psycopg.connect(c["db"]["admin_dsn"]) as conn:
            conn.execute("UPDATE workspace.users SET is_active=true WHERE id=%s", (USER_A,))


def test_candidate_binding_hash_conflict_and_explicit_user_commit(case):
    c = case
    project = c["ctx"]["project_id"]
    files = [{"path": "README.md", "content": "P0 candidate"}]
    payload = dict(project_id=project, base_revision=c["ctx"]["base_revision"], run_id=c["ctx"]["run_id"],
                   source_hash=compute_source_hash(files), files=files)
    url = f"/projects/{project}/candidates"
    assert c["api"].post(url, json=payload | {"source_hash": "0"*64}, headers=headers(c)).status_code == 409
    assert c["api"].post(url, json=payload | {"run_id": str(uuid4())}, headers=headers(c)).status_code == 403
    result = c["api"].post(url, json=payload, headers=headers(c))
    assert result.status_code == 200, result.text
    candidate = result.json()["candidate_id"]
    approval = {"project_id": project, "expected_revision": payload["base_revision"], "run_id": payload["run_id"],
                "source_hash": payload["source_hash"], "candidate_id": candidate, "approved": True}
    commit_url = f"/projects/{project}/files"
    assert c["api"].patch(commit_url, json=approval, headers=headers(c)).status_code in {401, 403}
    assert c["api"].patch(commit_url, json=approval).status_code == 401
    assert c["api"].patch(commit_url, json=approval | {"approved": False}, headers=c["user"]).status_code == 403
    assert c["api"].patch(commit_url, json=approval, headers=c["user"]).status_code == 409
    assert c["api"].post(f"/internal/runs/{payload['run_id']}/state", headers=c["service"],
        json={"run_authorization_grant": c["request"]["run_authorization_grant"], "status":"running"}).json()["status"] == "running"
    assert c["api"].post(f"/internal/runs/{payload['run_id']}/state", headers=c["service"], json={
        "run_authorization_grant": c["request"]["run_authorization_grant"], "status": "awaiting_user_approval",
        "candidate_id": candidate, "source_hash": payload["source_hash"]}).status_code == 200
    assert c["api"].patch(commit_url, json=approval | {"source_hash": "0"*64}, headers=c["user"]).status_code == 409
    committed = c["api"].patch(commit_url, json=approval, headers=c["user"])
    assert committed.status_code == 200, committed.text
    assert c["api"].patch(commit_url, json=approval, headers=c["user"]).json() == committed.json()
    assert c["captured"]["notified"] == payload["run_id"]
    assert c["api"].get(f"/projects/{project}/candidates/{candidate}", headers=c["user"]).json()["source_hash"] == payload["source_hash"]
    assert c["api"].post(f"/projects/{project}/runs/{payload['run_id']}/resume", headers=c["user"]).status_code == 202
    assert read(c).status_code == 401


def test_stale_candidate_and_revision_conflict(case):
    c = case
    project = c["ctx"]["project_id"]
    files = [{"path": "README.md", "content": "candidate"}]
    payload = dict(project_id=project, base_revision=c["ctx"]["base_revision"], run_id=c["ctx"]["run_id"],
                   source_hash=compute_source_hash(files), files=files)
    result = c["api"].post(f"/projects/{project}/candidates", headers=headers(c), json=payload)
    assert result.status_code == 200
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        conn.execute("INSERT INTO workspace.project_snapshots(project_id,label,source_revision,manifest,created_by) "
                     "VALUES (%s,'new head',2,'[]',%s)", (project, USER_A))
    assert c["api"].post(f"/projects/{project}/candidates", headers=headers(c), json=payload).status_code == 409
    state = {"run_authorization_grant": c["request"]["run_authorization_grant"], "status": "awaiting_user_approval",
             "candidate_id": result.json()["candidate_id"], "source_hash": payload["source_hash"]}
    assert c["api"].post(f"/internal/runs/{payload['run_id']}/state", headers=c["service"],
        json={"run_authorization_grant": c["request"]["run_authorization_grant"], "status":"running"}).json()["status"] == "running"
    assert c["api"].post(f"/internal/runs/{payload['run_id']}/state", headers=c["service"], json=state).status_code == 200
    approval = dict(project_id=project, expected_revision=payload["base_revision"], run_id=payload["run_id"],
                    source_hash=payload["source_hash"], candidate_id=result.json()["candidate_id"], approved=True)
    assert c["api"].patch(f"/projects/{project}/files", headers=c["user"], json=approval).status_code == 409


def test_user_cancel_revokes_read_renew_and_resume(case):
    c = case
    project, run = c["ctx"]["project_id"], c["ctx"]["run_id"]
    assert c["api"].get(f"/projects/{project}/runs/{run}", headers=c["user"]).json()["status"] == "pending"
    assert c["api"].post(f"/projects/{project}/runs/{run}/cancel", headers=c["user"]).status_code == 202
    assert read(c).status_code == 401
    assert c["api"].post("/internal/delegations/renew", headers=c["service"], json={
        "run_id": run, "refresh_token": c["token"]["refresh_token"]}).status_code == 401
    assert c["api"].post(f"/projects/{project}/runs/{run}/resume", headers=c["user"]).status_code == 409
