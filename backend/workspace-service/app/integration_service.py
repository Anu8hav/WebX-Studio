"""Transactional user receipts and delivery to the private Agent API."""
import hashlib
import json
import logging
import secrets
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from app import b06_service
from app.config import get_settings
from app.contracts import ArchitectureContract, PreviewView
from app.database import plain_session, runtime_session
from app.delegation_service import (
    _hash_secret, assignment_subject, create_run_for_delegation, deny, reassign_run,
)

STOP = {"cancel", "preview_stop"}
PHASES = {"queued", "planning", "awaiting_plan", "generating", "verifying", "repairing",
          "quality_review", "awaiting_user_approval", "approved", "rejected", "failed", "cancelled"}
STAGES = {"run", "supervisor", "architect", "architecture", "plan_approval", "generate", "testing", "repair",
          "verify", "quality_review", "candidate_review", "review", "generator", "tester", "human_review", "code_quality", "code_generation"}
logger = logging.getLogger(__name__)


def digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def agent(path, body):
    cfg = get_settings()
    if not cfg.agent_service_url or not cfg.internal_service_key:
        raise HTTPException(503, "Agent unavailable")
    try:
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            response = client.post(cfg.agent_service_url.rstrip("/") + "/internal/runs/" + path,
                                   headers={"X-Internal-Service-Key": cfg.internal_service_key}, json=body)
            if response.status_code in {401, 404, 409, 422}:
                raise HTTPException(response.status_code, "Agent request rejected")
            response.raise_for_status()
            result = response.json()
            if isinstance(result, dict):
                return result
    except (ValueError, httpx.HTTPError):
        pass
    raise HTTPException(503, "Agent unavailable")


def replay(conn, actor, route, key, body):
    scope = (actor, route, _hash_secret(key))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (digest(scope),))
    row = conn.execute("SELECT fingerprint,resource_id::text FROM orchestration.integration_requests "
                       "WHERE actor=%s AND route=%s AND key_hash=%s", scope).fetchone()
    fingerprint = digest(body)
    if row and row[0] != fingerprint:
        raise HTTPException(409, "Idempotency key conflict")
    return scope + (fingerprint,), row[1] if row else None


def remember(conn, scope, project, resource):
    conn.execute("INSERT INTO orchestration.integration_requests VALUES (%s,%s,%s,%s,%s,%s)",
                 scope + (project, resource))


def project_create(actor, key, body):
    with runtime_session(actor) as conn:
        scope, previous = replay(conn, actor, "POST projects", key, body)
        if previous:
            return b06_service.get_project(actor, previous, connection=conn)
        project = b06_service.create_project(actor, **body, connection=conn)
        remember(conn, scope, project["id"], project["id"])
        return project


def run_create(actor, project, key, prompt, dispatch):
    with runtime_session(actor) as conn:
        scope, previous = replay(conn, actor, f"POST {project}/runs", key, {"prompt": prompt})
        if previous:
            run = load_run(conn, actor, project, previous)
            delivered = conn.execute("SELECT status='applied' FROM orchestration.integration_commands "
                                     "WHERE run_id=%s AND kind='dispatch'", (previous,)).fetchone()[0]
            return dict(run_id=previous, project_id=project, workspace_id=run["workspace_id"],
                        base_revision=run["base_revision"], dispatched=delivered, idempotent_replay=True)
        ctx, secret = create_run_for_delegation(user_id=actor, project_id=project, prompt=prompt,
                                                settings=get_settings(), connection=conn)
        remember(conn, scope, project, ctx["run_id"])
        conn.execute("""INSERT INTO orchestration.integration_commands(actor,run_id,assignment_id,kind,due_at)
                        SELECT user_id,run_id,id,'dispatch',now()+interval '30 seconds'
                        FROM orchestration.run_delegation_grants WHERE secret_hash=%s""", (_hash_secret(secret),))
    delivered = send_run(ctx, secret, prompt, dispatch)
    return {k: ctx[k] for k in ("run_id", "project_id", "workspace_id", "base_revision")} | {
        "dispatched": delivered, "idempotent_replay": False}


def send_run(ctx, secret, prompt, dispatch):
    try:
        dispatch(ctx, secret, prompt)
    except HTTPException as exc:
        if exc.status_code in {401,403,409,422}:
            with runtime_session(ctx["user_id"]) as conn:
                conn.execute("""UPDATE orchestration.integration_commands SET status='failed',due_at=NULL
                                WHERE run_id=%s AND kind='dispatch' AND assignment_id=(
                                    SELECT id FROM orchestration.run_delegation_grants WHERE secret_hash=%s)""",
                             (ctx["run_id"], _hash_secret(secret)))
        return False
    with runtime_session(ctx["user_id"]) as conn:
        conn.execute("""UPDATE orchestration.integration_commands SET status='applied',due_at=NULL
                        WHERE run_id=%s AND kind='dispatch' AND assignment_id=(
                            SELECT id FROM orchestration.run_delegation_grants WHERE secret_hash=%s)""",
                     (ctx["run_id"], _hash_secret(secret)))
    return True


def load_run(conn, actor, project, run_id, lock=False):
    row = conn.execute("""
        SELECT r.id::text,r.project_id::text,r.base_revision_id::text,r.status,r.workspace_id::text,
               c.id::text,c.source_hash,c.committed_revision_id::text,r.authorized_service
        FROM orchestration.agent_runs r LEFT JOIN workspace.candidate_snapshots c
          ON c.id=r.approval_candidate_id AND c.run_id=r.id AND c.base_revision=r.base_revision_id
         AND c.project_id=r.project_id AND c.created_by=r.user_id
        WHERE r.id=%s AND r.project_id=%s AND r.user_id=%s AND r.base_revision_id IS NOT NULL
          AND app.is_member(r.workspace_id)
    """ + (" FOR UPDATE OF r" if lock else ""), (run_id, project, actor)).fetchone()
    if not row:
        raise HTTPException(404, "Run not found")
    return dict(zip(("run_id","project_id","base_revision","status","workspace_id",
                     "candidate_id","source_hash","revision_id","service"), row))


def binding(run):
    return {k: run[k] for k in ("project_id","base_revision")}


def observation(run, after=0, limit=100):
    try:
        data = agent(run["run_id"] + "/view", dict(binding(run), after=after, limit=limit))
        if binding(run) != binding(data) or data["phase"] not in PHASES:
            raise ValueError
        plan = data["plan"]
        if plan is not None:
            ArchitectureContract.model_validate(plan)
        if data["plan_hash"] != (digest(plan) if plan is not None else None):
            raise ValueError
        if run["candidate_id"] and any(run[k] != data[k] for k in ("candidate_id","source_hash")):
            raise ValueError
        events = []
        if len(data["events"]) > limit:
            raise ValueError
        for event in data["events"]:
            if (event["run_id"] != run["run_id"] or type(event["sequence"]) is not int
                    or event["sequence"] <= after or event["state"] not in PHASES):
                raise ValueError
            after = event["sequence"]
            stage = event["stage"] if event["stage"] in STAGES else "run"
            timestamp = datetime.fromisoformat(event["timestamp"])
            if timestamp.tzinfo is None:
                raise ValueError
            events.append(dict(run_id=run["run_id"], sequence=after, stage=stage, state=event["state"],
                               timestamp=timestamp.astimezone(timezone.utc), metadata={},
                               message=event["state"].replace("_"," ").capitalize()))
        if data["next_after"] != after:
            raise ValueError
        return dict(phase=data["phase"], plan=plan, plan_hash=data["plan_hash"],
                    events=events, next_after=after)
    except (KeyError, ValueError, TypeError, HTTPException):
        raise HTTPException(503, "Agent progress unavailable") from None


def preview_binding(run):
    if (run["status"] not in {"awaiting_user_approval","completed"} or not run["candidate_id"]
            or (run["status"] == "completed") != bool(run["revision_id"])):
        raise HTTPException(409, "No eligible candidate")
    return {k: run[k] for k in ("candidate_id","source_hash")}


def preview_read(run, action):
    target = preview_binding(run)
    try:
        response = agent(run["run_id"] + "/preview/" + action, binding(run) | target)
        if action == "url":
            url = response["preview_url"]
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or "\\" in url:
                raise ValueError
            return {"preview_url": url}
        view = PreviewView.model_validate(response).model_dump(mode="json")
        if any(view[k] != run[k] for k in ("run_id","candidate_id","source_hash")):
            raise ValueError
        if view["expires_at"]:
            view["expires_at"] = datetime.fromisoformat(view["expires_at"]).isoformat()
        if view["error_code"]:
            view["error_code"] = "preview_failed"
        return view
    except HTTPException as exc:
        if exc.status_code in (404,409):
            raise HTTPException(409, "Preview unavailable") from None
    except (TypeError, ValueError, KeyError):
        pass
    raise HTTPException(503, "Preview unavailable")


def run_view(actor, project, run_id):
    with runtime_session(actor) as conn:
        run = load_run(conn, actor, project, run_id)
        cancel = conn.execute("SELECT id,status,cleanup_status FROM orchestration.integration_commands "
                              "WHERE run_id=%s AND kind='cancel'", (run_id,)).fetchone()
    result = {k: v for k,v in run.items() if k not in ("workspace_id","service")}
    result.update(agent_available=False, phase=None, plan=None, plan_hash=None, preview=None,
                  cancellation=dict(zip(("command_id","delivery","cleanup_status"), cancel)) if cancel else None)
    try:
        data = observation(run)
        result.update(agent_available=True, phase=data["phase"], plan=data["plan"], plan_hash=data["plan_hash"])
        if run["candidate_id"] and run["status"] in {"completed","awaiting_user_approval"}:
            result["preview"] = preview_read(run, "status")
    except HTTPException:
        pass
    return result


def enqueue(actor, project, run_id, key, kind, payload):
    route = f"POST {project}/{run_id}/{kind}"
    with runtime_session(actor) as conn:
        if kind == "preview_start" and not conn.execute(
            "SELECT id FROM workspace.projects WHERE id=%s AND status='active' FOR SHARE", (project,),
        ).fetchone():
            raise HTTPException(409, "Reopen the archived project before starting a preview.")
        run = load_run(conn, actor, project, run_id)
        scope, old = replay(conn, actor, route, key, payload)
        if old:
            status = conn.execute("SELECT status FROM orchestration.integration_commands WHERE id=%s",
                                  (old,)).fetchone()[0]
            return dict(command_id=old, run_id=run_id, status=status, idempotent_replay=True)
        if kind == "plan_approval":
            if run["status"] != "running":
                raise HTTPException(409, "Inactive run")
            view = observation(run)
            if view["phase"] != "awaiting_plan" or view["plan_hash"] != payload["expected_plan_hash"]:
                raise HTTPException(409, "Plan changed")
        run = load_run(conn, actor, project, run_id, lock=True)
        if kind == "cancel":
            existing = conn.execute("SELECT id,status FROM orchestration.integration_commands "
                                    "WHERE run_id=%s AND kind='cancel'", (run_id,)).fetchone()
            if existing:
                remember(conn, scope, project, existing[0])
                return dict(command_id=existing[0],run_id=run_id,status=existing[1],idempotent_replay=True)
            if run["status"] not in {"pending","running","awaiting_user_approval"}:
                raise HTTPException(409, "Inactive run")
        elif kind == "plan_approval":
            if run["status"] != "running" or conn.execute(
                    "SELECT 1 FROM orchestration.integration_commands WHERE run_id=%s "
                    "AND kind='plan_approval' AND status='pending'", (run_id,)).fetchone():
                raise HTTPException(409, "Plan decision unavailable")
        else:
            target = preview_binding(run)
            if kind == "preview_start" and payload != target:
                raise HTTPException(409, "Candidate changed")
            payload = target
        assignment = conn.execute("""
            SELECT id FROM orchestration.run_delegation_grants WHERE run_id=%s AND service=%s
            AND grant_kind='run_authorization' AND revoked_at IS NULL FOR UPDATE
        """, (run_id, run["service"])).fetchone()
        if not assignment:
            raise HTTPException(409, "Redispatch required")
        if kind == "cancel":
            conn.execute("UPDATE orchestration.agent_runs SET status='cancelled' WHERE id=%s", (run_id,))
            conn.execute("UPDATE orchestration.run_delegation_grants SET revoked_at=now(),terminal_revocation=true "
                         "WHERE run_id=%s AND revoked_at IS NULL", (run_id,))
            conn.execute("UPDATE orchestration.integration_commands SET status='failed',due_at=NULL "
                         "WHERE run_id=%s AND status='pending' AND kind<>'preview_stop'", (run_id,))
        command = conn.execute("""
            INSERT INTO orchestration.integration_commands(actor,run_id,assignment_id,kind,payload)
            VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (actor,run_id,assignment[0],kind,Jsonb(payload))).fetchone()[0]
        remember(conn, scope, project, command)
        return dict(command_id=command,run_id=run_id,status="pending",idempotent_replay=False)


def verify(run_id, command_id, service, proof):
    stop = "stop_authorization" in proof
    secret = next(iter(proof.values()))
    with plain_session() as conn:
        result = conn.execute("SELECT app.verify_stop(%s,%s,%s,%s,%s)",
                              (run_id,command_id,service,_hash_secret(secret),stop)).fetchone()[0]
        if result:
            return result
    if stop:
        deny()
    actor = assignment_subject(run_id, secret, service)
    with runtime_session(actor) as conn:
        row = conn.execute("""
            SELECT g.project_id::text,c.kind,c.payload,c.created_at,g.base_revision_id::text
            FROM orchestration.integration_commands c JOIN orchestration.run_delegation_grants g
            ON g.id=c.assignment_id AND g.run_id=c.run_id AND g.user_id=c.actor
            WHERE c.run_id=%s AND c.id=%s AND c.actor=%s AND g.secret_hash=%s AND g.service=%s
              AND g.grant_kind='run_authorization' AND g.expires_at>now() AND g.revoked_at IS NULL
              AND c.kind IN ('plan_approval','preview_start') AND c.status='pending'
        """, (run_id, command_id, actor, _hash_secret(secret), service)).fetchone()
        if not row:
            deny()
        project,kind,payload,created,base = row
        run = load_run(conn, actor, project, run_id, lock=True)
        if (run["service"] != service or run["base_revision"] != base or not conn.execute(
                "SELECT 1 FROM orchestration.run_delegation_grants WHERE secret_hash=%s "
                "AND revoked_at IS NULL AND expires_at>now() FOR SHARE", (_hash_secret(secret),)).fetchone()):
            deny()
        result = dict(command_id=command_id,run_id=run_id,kind=kind,payload=payload,
                      created_at=created,**binding(run))
        if kind == "preview_start":
            if preview_binding(run) != payload:
                raise HTTPException(409, "Candidate changed")
            files = conn.execute("SELECT files FROM workspace.candidate_snapshots "
                                 "WHERE id=%s AND created_by=%s", (run["candidate_id"],actor)).fetchone()[0]
            result["candidate"] = dict(payload, files=files, run_id=run_id, base_revision=base,
                                       committed=bool(run["revision_id"]), revision_id=run["revision_id"])
        elif run["status"] != "running":
            raise HTTPException(409, "Inactive run")
        return result


def deliver(actor, command_id, dispatch):
    # Lease under row lock, then release before Agent calls back into Workspace.
    with runtime_session(actor) as conn:
        row = conn.execute("""
            UPDATE orchestration.integration_commands SET attempts=attempts+1,due_at=now()+interval '60 seconds'
            WHERE id=%s AND due_at<=now()
            RETURNING kind,run_id::text,attempts,assignment_id
        """, (command_id,)).fetchone()
        if not row:
            return
        kind, run_id, attempt, generation = row
        project = conn.execute("SELECT project_id::text FROM orchestration.agent_runs WHERE id=%s",
                               (run_id,)).fetchone()
        run = load_run(conn, actor, project[0], run_id) if project else None
        body = {"command_id": command_id}
        if kind in STOP:
            proof = secrets.token_urlsafe(32)
            conn.execute("UPDATE orchestration.integration_commands SET stop_hash=%s,"
                         "stop_expires=now()+interval '300 seconds' WHERE id=%s", (_hash_secret(proof),command_id))
            body["stop_authorization"] = proof
            if not run:
                run = conn.execute("SELECT app.verify_stop(%s,%s,%s,%s,true)",
                                   (run_id,command_id,get_settings().internal_service_identity,
                                    _hash_secret(proof))).fetchone()[0]
                if not run:
                    deny()
    status, cleanup = "pending","pending"
    delay = min(30, 2 ** min(attempt,5))
    try:
        if kind == "dispatch":
            if run and run["status"] in {"pending","running","completed","awaiting_user_approval"}:
                send_run(*reassign_run(actor, project[0], run_id), dispatch)
                return
            status = "failed"
        else:
            path = run_id + "/commands"
            state = None
            if run:
                try:
                    state = agent(path + "/" + command_id + "/status", binding(run))
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise
            if state is not None:
                if (state.get("command_id") != command_id or state.get("run_id") != run_id
                        or state.get("status") not in ("pending","applied","failed")
                        or state.get("cleanup_status") not in ("pending","complete","failed")):
                    raise HTTPException(503, "Invalid command status")
                status, cleanup = state["status"], state["cleanup_status"]
            if kind in STOP and status == "applied" and cleanup != "complete":
                status = "failed"
            if status == "pending" or (kind in STOP and status == "failed"):
                if kind == "preview_start" and run["status"] == "completed" and not state and attempt == 1:
                    ctx,secret,prompt = reassign_run(actor,project[0],run_id)
                    if not send_run(ctx,secret,prompt,dispatch):
                        return
                ack = agent(path, body)
                if ack != dict(command_id=command_id,run_id=run_id,status="accepted"):
                    raise HTTPException(503, "Invalid acknowledgement")
                delay = 2
    except HTTPException as exc:
        if exc.status_code in {409,422} or (exc.status_code == 401 and kind not in STOP and attempt > 2):
            status = "failed"
        elif exc.status_code == 401 and kind not in STOP and run and attempt <= 2:
            send_run(*reassign_run(actor, project[0], run_id), dispatch)
            return
    retry = status == "pending" or (kind in STOP and status == "failed")
    with runtime_session(actor) as conn:
        conn.execute("""UPDATE orchestration.integration_commands SET status=%s,cleanup_status=%s,
                     due_at=CASE WHEN %s THEN now()+%s*interval '1 second' END
                     WHERE id=%s AND assignment_id=%s AND status<>'applied' AND attempts=%s""",
                     (status,cleanup,retry,delay,command_id,generation,attempt))


def dispatch_due(dispatch):
    with plain_session() as conn:
        due = conn.execute("SELECT * FROM app.integration_due()").fetchall()
    for actor,command in due:
        try:
            deliver(str(actor), str(command), dispatch)
        except Exception:
            logger.warning("Agent delivery deferred")
