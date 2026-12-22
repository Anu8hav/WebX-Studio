"""Workspace-owned delegation. Hashes persist; credentials travel server to server."""
from dataclasses import dataclass, field
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
import jwt
from fastapi import HTTPException

from app.database import plain_session, runtime_session
from app.i03_service import _canonical_id

SCOPES = "project.files.read project.candidates.write"
ACTIVE = {"pending", "running"}


def deny():
    raise HTTPException(401, "Unauthorized")


def _hash_secret(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def _context(conn, run_id, *, lock=False):
    row = conn.execute(
        "SELECT r.id,r.project_id,p.workspace_id,r.user_id,r.status,r.base_revision_id,r.authorized_service "
        "FROM orchestration.agent_runs r JOIN workspace.projects p ON p.id=r.project_id WHERE r.id=%s"
        + (" FOR UPDATE OF r" if lock else ""), (run_id,),
    ).fetchone()
    if row is None:
        deny()
    keys = ("run_id", "project_id", "workspace_id", "user_id", "status", "base_revision", "service")
    ctx = dict(zip(keys, [str(x) if x is not None else None for x in row]))
    member = conn.execute("SELECT app.is_member(%s)", (ctx["workspace_id"],)).fetchone()
    if not member[0] or not ctx["base_revision"]:
        deny()
    return ctx


def assignment_subject(run_id, secret, service, dsn=None):
    if not secret or len(secret) > 500:
        deny()
    with plain_session(dsn) as conn:
        row = conn.execute("SELECT app.delegation_subject(%s,%s,%s)",
                           (_canonical_id(run_id), _hash_secret(secret), service)).fetchone()
    if not row or row[0] is None:
        deny()
    return str(row[0])


def _assignment(conn, ctx):
    secret = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO orchestration.run_delegation_grants "
        "(run_id,project_id,workspace_id,user_id,base_revision_id,service,scope,grant_kind,secret_hash,expires_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,'run_authorization',%s,%s)",
        (ctx["run_id"], ctx["project_id"], ctx["workspace_id"], ctx["user_id"],
         ctx["base_revision"], ctx["service"], SCOPES, _hash_secret(secret),
         datetime.now(timezone.utc) + timedelta(hours=24)),
    )
    return secret


def create_run_for_delegation(*, user_id, project_id, prompt, settings, dsn=None, connection=None):
    user_id, project_id = _canonical_id(user_id), _canonical_id(project_id)
    service = settings.internal_service_identity
    if service not in {s.strip() for s in settings.delegation_authorized_services.split(",")}:
        deny()
    with (nullcontext(connection) if connection else runtime_session(user_id, dsn)) as conn:
        project = conn.execute("SELECT workspace_id FROM workspace.projects WHERE id=%s AND status='active' FOR SHARE",
                               (project_id,)).fetchone()
        if project is None:
            raise HTTPException(404, "Project not found")
        snap = conn.execute("SELECT id FROM workspace.project_snapshots WHERE project_id=%s "
                            "ORDER BY created_at DESC,id DESC LIMIT 1", (project_id,)).fetchone()
        if snap is None:
            raise HTTPException(409, "Project has no base revision")
        ctx = dict(run_id=str(uuid4()), project_id=project_id, workspace_id=str(project[0]),
                   user_id=user_id, base_revision=str(snap[0]), service=service)
        conn.execute(
            "INSERT INTO orchestration.agent_runs "
            "(id,project_id,workspace_id,user_id,prompt,status,base_revision_id,authorized_service) "
            "VALUES (%s,%s,%s,%s,%s,'pending',%s,%s)",
            (ctx["run_id"], project_id, ctx["workspace_id"], user_id, prompt, ctx["base_revision"], service),
        )
        secret = _assignment(conn, ctx)
    return ctx, secret


def reassign_run(user_id, project_id, run_id, dsn=None):
    with runtime_session(user_id, dsn) as conn:
        ctx = _context(conn, _canonical_id(run_id), lock=True)
        if ctx["user_id"] != user_id or ctx["project_id"] != _canonical_id(project_id):
            deny()
        # Completed runs may be redispatched only to recover the approval receipt.
        # Issuance and renewal still reject completed runs unconditionally.
        if ctx["status"] not in ACTIVE | {"awaiting_user_approval", "completed"}:
            raise HTTPException(409, "Run is not active")
        conn.execute("UPDATE orchestration.run_delegation_grants SET revoked_at=now() WHERE run_id=%s", (run_id,))
        secret = _assignment(conn, ctx)
        conn.execute("""UPDATE orchestration.integration_commands SET assignment_id=g.id,
                        due_at=CASE WHEN kind='dispatch' THEN now()+interval '30 seconds' ELSE now() END,
                        attempts=CASE WHEN kind='dispatch' THEN 0 ELSE attempts END,status='pending'
                        FROM orchestration.run_delegation_grants g
                        WHERE integration_commands.run_id=%s AND g.secret_hash=%s
                        AND (kind='dispatch' OR (status='pending' AND kind IN ('plan_approval','preview_start')))""",
                     (run_id, _hash_secret(secret)))
        prompt = conn.execute("SELECT prompt FROM orchestration.agent_runs WHERE id=%s", (run_id,)).fetchone()[0]
    return ctx, secret, prompt


@dataclass(frozen=True)
class DelegationIssueResult:
    token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_at: str
    scope: str
    run_id: str
    project_id: str
    workspace_id: str
    base_revision: str


def _issue(*, run_id, service, scope, secret, kind, settings, dsn):
    scopes = set(scope.split())
    if not scopes or not scopes <= settings.delegation_allowed_scopes:
        deny()
    scope = " ".join(s for s in SCOPES.split() if s in scopes)
    user_id = assignment_subject(run_id, secret, service, dsn)
    with runtime_session(user_id, dsn) as conn:
        ctx = _context(conn, run_id, lock=True)
        if ctx["status"] not in ACTIVE or ctx["service"] != service:
            raise HTTPException(409, "Run is not active")
        grant = conn.execute(
            "SELECT id,scope FROM orchestration.run_delegation_grants WHERE run_id=%s "
            "AND service=%s AND secret_hash=%s AND grant_kind=%s AND revoked_at IS NULL "
            "AND used_at IS NULL AND expires_at>now() FOR UPDATE",
            (run_id, service, _hash_secret(secret), kind),
        ).fetchone()
        if grant is None or not scopes <= set(grant[1].split()):
            deny()
        now = datetime.now(timezone.utc)
        exp = now + timedelta(seconds=settings.delegation_ttl_seconds)
        jti = str(uuid4())
        claims = dict(iss=settings.delegation_issuer, aud=settings.delegation_audience,
                      sub=user_id, user=user_id, workspace=ctx["workspace_id"], project=ctx["project_id"],
                      run=run_id, base_revision=ctx["base_revision"], service=service, scope=scope,
                      iat=int(now.timestamp()), exp=int(exp.timestamp()), jti=jti)
        if not settings.delegation_private_key:
            raise HTTPException(503, "Delegation issuance unavailable")
        try:
            key = serialization.load_pem_private_key(
                settings.delegation_private_key.replace("\\n", "\n").encode(), password=None)
            token = jwt.encode(claims, key, algorithm="RS256")
        except (ValueError, TypeError):
            raise HTTPException(503, "Delegation issuance unavailable") from None
        refresh = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO orchestration.run_delegation_grants "
            "(run_id,project_id,workspace_id,user_id,base_revision_id,service,scope,grant_kind,secret_hash,jti,parent_grant_id,expires_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,'refresh',%s,%s,%s,%s)",
            (run_id, ctx["project_id"], ctx["workspace_id"], user_id, ctx["base_revision"], service,
             scope, _hash_secret(refresh), jti, grant[0], now+timedelta(seconds=settings.delegation_refresh_ttl_seconds)),
        )
        if kind == "refresh":
            conn.execute("UPDATE orchestration.run_delegation_grants SET used_at=now() WHERE id=%s", (grant[0],))
        return DelegationIssueResult(token, refresh, exp.isoformat(), scope, run_id,
                                     ctx["project_id"], ctx["workspace_id"], ctx["base_revision"])


def issue_initial_delegation(*, run_id, service, scope, run_authorization_grant, settings, dsn=None):
    return _issue(run_id=_canonical_id(run_id), service=service, scope=scope, secret=run_authorization_grant,
                  kind="run_authorization", settings=settings, dsn=dsn)


def renew_delegation(*, run_id, service, scope, refresh_token, settings, dsn=None):
    return _issue(run_id=_canonical_id(run_id), service=service, scope=scope, secret=refresh_token,
                  kind="refresh", settings=settings, dsn=dsn)


def validate_persisted_delegation(identity, dsn=None, *, connection=None):
    with (runtime_session(identity.user_id, dsn) if connection is None else nullcontext(connection)) as conn:
        ctx = _context(conn, identity.run_id, lock=True)
        if (ctx["status"] not in ACTIVE or ctx["user_id"] != identity.user_id
                or ctx["project_id"] != identity.project_id or ctx["workspace_id"] != identity.workspace_id
                or ctx["base_revision"] != identity.base_revision or ctx["service"] != identity.service):
            deny()
        grant = conn.execute(
            "SELECT 1 FROM orchestration.run_delegation_grants WHERE run_id=%s AND jti=%s "
            "AND service=%s AND scope=%s AND revoked_at IS NULL AND used_at IS NULL AND expires_at>now() FOR SHARE",
            (identity.run_id, identity.jti, identity.service, identity.scope),
        ).fetchone()
        if grant is None:
            deny()


def run_service_state(run_id, secret, service, new_status=None, dsn=None, *, candidate_id=None, source_hash=None):
    user_id = assignment_subject(run_id, secret, service, dsn)
    with runtime_session(user_id, dsn) as conn:
        ctx = _context(conn, run_id, lock=True)
        proof = conn.execute("SELECT 1 FROM orchestration.run_delegation_grants WHERE run_id=%s "
                             "AND secret_hash=%s AND grant_kind='run_authorization' AND revoked_at IS NULL "
                             "AND expires_at>now()", (run_id, _hash_secret(secret))).fetchone()
        if proof is None:
            deny()
        if new_status:
            edges = {"pending": {"running","cancelled","failed"},
                     "running": {"running","awaiting_user_approval","cancelled","failed"},
                     "awaiting_user_approval": {"cancelled","failed"}}
            if new_status not in edges.get(ctx["status"], set()):
                raise HTTPException(409, "Invalid run transition")
            if new_status == "awaiting_user_approval":
                candidate = conn.execute("SELECT id FROM workspace.candidate_snapshots WHERE id=%s "
                    "AND run_id=%s AND project_id=%s AND base_revision=%s AND source_hash=%s AND NOT committed "
                    "AND created_by=app.current_user_id()",
                    (candidate_id, run_id, ctx["project_id"], ctx["base_revision"], source_hash)).fetchone()
                if candidate is None:
                    raise HTTPException(409, "Verified candidate binding required")
            conn.execute("UPDATE orchestration.agent_runs SET status=%s,approval_candidate_id=%s WHERE id=%s",
                         (new_status, candidate_id if new_status == "awaiting_user_approval" else None, run_id))
            ctx["status"] = new_status
            if new_status in {"cancelled", "failed"}:
                conn.execute("UPDATE orchestration.run_delegation_grants SET revoked_at=now(),terminal_revocation=true "
                             "WHERE run_id=%s AND revoked_at IS NULL", (run_id,))
        rows = conn.execute(
            "SELECT id,source_hash,base_revision,committed_revision_id FROM workspace.candidate_snapshots "
            "WHERE run_id=%s AND committed=true", (run_id,),
        ).fetchall()
    return {"status": ctx["status"], "project_id": ctx["project_id"], "base_revision": ctx["base_revision"], "approvals": [dict(candidate_id=str(r[0]), source_hash=r[1],
            base_revision=str(r[2]), revision_id=str(r[3])) for r in rows]}
