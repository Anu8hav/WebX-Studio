"""Frozen browser and command contracts against the disposable P0 database."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from app import integration_service as service
from app.contracts import compute_source_hash
from app.database import runtime_session
from test_p0_delegation import case, b056_pg, headers, pytestmark, USER_A, USER_B


def routes(c):
    project = "/projects/" + c["project"]["id"]
    return project, project + "/runs/" + c["ctx"]["run_id"]


def ready(c):
    project, run = routes(c)
    ctx = c["ctx"]
    files = [{"path":"src/index.js","content":"const x = 42;"}]
    body = dict(project_id=ctx["project_id"],base_revision=ctx["base_revision"],run_id=ctx["run_id"],
                source_hash=compute_source_hash(files),files=files)
    candidate = c["api"].post(project+"/candidates",headers=headers(c),json=body).json()["candidate_id"]
    replay = c["api"].post(project+"/candidates",headers=headers(c),json=body)
    assert replay.json()["candidate_id"] == candidate
    target = dict(candidate_id=candidate,source_hash=body["source_hash"])
    state = "/internal/runs/"+ctx["run_id"]+"/state"
    proof = {"run_authorization_grant":c["captured"]["secret"]}
    for status,code in [("awaiting_user_approval",409),("running",200),("awaiting_user_approval",200),
                        ("running",409),("completed",409)]:
        result = c["api"].post(state,headers=c["service"],json=dict(proof,status=status,**target))
        assert result.status_code == code, result.text
        if code == 200:
            assert result.json()["status"] == status
    return target,dict(target,expected_revision=ctx["base_revision"],project_id=ctx["project_id"],
                       run_id=ctx["run_id"],approved=True)


def test_reopen_and_exact_preview(case,monkeypatch):
    c = case
    api,user = c["api"],c["user"]
    project,run = routes(c)
    assert c["project"]["workspace_id"] in {w["id"] for w in api.get("/workspaces",headers=user).json()}
    assert c["project"] in api.get("/projects",headers=user).json()
    assert api.get(project+"/source",headers=user).json()["files"] == []
    assert api.get(project+"/source",params={"revision_id":str(uuid4())},headers=user).status_code == 404
    assert api.post(project+"/source/batch",headers=user,json={"paths":["foo"]}).status_code == 422
    assert api.post(project+"/source/batch",headers=user,content=b"x"*65537).status_code == 413
    assert api.get(project+"/source",headers=user | c["service"]).status_code in (401,403)
    target,approval = ready(c)
    start = run+"/preview/start"
    assert api.post(start,headers=user,json=dict(target,files=[])).status_code == 422
    assert api.post(start,headers=user,json=dict(target,source_hash="a"*64)).status_code == 409
    ack = api.post(start,headers=user,json=target)
    assert ack.status_code == 202, ack.text
    cid = ack.json()["command_id"]
    verify = f"/internal/runs/{approval['run_id']}/commands/{cid}/verify"
    proof = {"run_authorization_grant":c["captured"]["secret"]}
    assert api.post(verify,headers=c["service"],json={"stop_authorization":proof["run_authorization_grant"]}).status_code == 401
    verified = api.post(verify,headers=c["service"],json=proof)
    assert verified.json()["candidate"]["files"][0]["path"] == "src/index.js"
    committed = api.patch(project+"/files",headers=user,json=approval).json()
    head = api.get(project,headers=user).json()
    assert head["snapshot_id"] == committed["revision_id"]
    assert head["source_hash"] == target["source_hash"]
    assert api.get(project+"/source",headers=user).json()["source_hash"] == target["source_hash"]
    batch = dict(revision_id=head["snapshot_id"],paths=["src/index.js"])
    assert api.post(project+"/source/batch",headers=user,json=batch).json()["files"][0]["content"] == "const x = 42;"
    assert api.post(run+"/cancel",headers=user).status_code == 409
    assert api.post(run+"/resume",headers=user).status_code == 202
    assert api.post(verify,headers=c["service"],json=proof).status_code == 401
    proof["run_authorization_grant"] = c["captured"]["secret"]
    assert api.post(verify,headers=c["service"],json=proof).json()["candidate"]["revision_id"] == head["snapshot_id"]
    monkeypatch.setattr(service,"agent",lambda *args:{"preview_url":"https://example.test/signed","key":"private"})
    response = api.get(run+"/preview/url",headers=user)
    assert response.headers["cache-control"] == "no-store" and "private" not in response.text
    with runtime_session(USER_B) as conn:
        assert not conn.execute("SELECT * FROM orchestration.integration_commands WHERE id=%s",(cid,)).fetchone()


def test_concurrent_replay(case):
    c = case
    api,user = c["api"],c["user"]
    project,run = routes(c)
    prompt = {"prompt":"Build an accessible item manager"}
    assert api.post(project+"/runs",json=prompt,headers={"Authorization":user["Authorization"]}).status_code == 422
    assert api.post(project+"/runs",json=prompt,headers=user).json()["idempotent_replay"]
    assert api.post(project+"/runs",json={"prompt":"Build a different manager"},headers=user).status_code == 409
    key = user | {"Idempotency-Key":str(uuid4())}
    def create(_):
        return api.post(project+"/runs",json=prompt,headers=key).json()
    with ThreadPoolExecutor(4) as pool:
        responses = list(pool.map(create,range(4)))
    assert len({r["run_id"] for r in responses}) == 1
    assert sum(r["idempotent_replay"] for r in responses) == 3


def test_stop_only_and_reconciliation(case,monkeypatch):
    c = case
    api,user = c["api"],c["user"]
    project,run = routes(c)
    old = c["captured"]["secret"]
    assert api.post(run+"/resume",headers=user).status_code == 202
    ack = api.post(run+"/cancel",headers=user).json()
    cid = ack["command_id"]
    assert api.post(run+"/cancel",headers=user).json()["idempotent_replay"]
    verify = f"/internal/runs/{ack['run_id']}/commands/{cid}/verify"
    def check(**body):
        return api.post(verify,headers=c["service"],json=body)
    assert check(run_authorization_grant=old).status_code == 401
    assert check(run_authorization_grant=c["captured"]["secret"]).json()["kind"] == "cancel"
    sent = {}
    def agent(path, body):
        if path.endswith("/status"):
            raise service.HTTPException(404,"Not recorded")
        sent.update(body)
        return dict(command_id=cid,run_id=ack["run_id"],status="accepted")
    monkeypatch.setattr(service,"agent",agent)
    service.deliver(USER_A,cid,None)
    stop = sent["stop_authorization"]
    assert check(stop_authorization=stop).json()["payload"] == {}
    assert check(stop_authorization=stop,run_authorization_grant=old).status_code == 422
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        row = conn.execute("SELECT * FROM orchestration.integration_commands WHERE id=%s",(cid,)).fetchone()
        assert stop not in str(row)
        conn.execute("UPDATE orchestration.integration_commands SET due_at=now() WHERE id=%s",(cid,))
        ws = c["ctx"]["workspace_id"]
        conn.execute("SELECT set_config('app.user_id',%s,true)",(USER_A,))
        conn.execute("INSERT INTO workspace.workspace_members(workspace_id,user_id,role) VALUES (%s,%s,'member')",
                     (ws,USER_B))
        conn.execute("SELECT workspace.transfer_workspace_ownership(%s,%s)",(ws,USER_B))
        conn.execute("DELETE FROM workspace.workspace_members WHERE workspace_id=%s AND user_id=%s",
                     (c["ctx"]["workspace_id"],USER_A))
    assert check(stop_authorization=stop).status_code == 200
    assert api.get(project+"/source",headers=user).status_code == 404
    service.deliver(USER_A,cid,None)
    assert check(stop_authorization=stop).status_code == 401
    assert check(stop_authorization=sent["stop_authorization"]).status_code == 200


def test_plan_projection_and_commands(case,monkeypatch):
    c = case
    api,user = c["api"],c["user"]
    _,run = routes(c)
    ctx = c["ctx"]
    state = "/internal/runs/"+ctx["run_id"]+"/state"
    assert api.post(state,headers=c["service"],json={"run_authorization_grant":c["captured"]["secret"],
                                                    "status":"running"}).json()["status"] == "running"
    plan = dict(title="Items",summary="Item manager",audience="Everyone",pages=["Home"],
                entities=[dict(name="Item",fields=[dict(name="name",type="string")])],
                api_operations=[dict(method="GET",path="/items",purpose="List")],acceptance_checks=["List items"])
    view = dict(service.binding(ctx),phase="awaiting_plan",plan=plan,plan_hash=service.digest(plan),
                events=[dict(run_id=ctx["run_id"],sequence=1,state="planning",stage="secret",
                             timestamp="2026-12-22T00:00:00Z",message="secret",metadata={"secret":True})],next_after=1)
    monkeypatch.setattr(service,"agent",lambda *args:view)
    assert "secret" not in api.get(run+"/events",headers=user).text
    assert api.get(run,headers=user).json()["plan"] == plan
    body = dict(approved=True,expected_plan_hash=view["plan_hash"])
    url = run+"/plan-approval"
    assert api.post(url,json=dict(body,revise=True),headers=user).status_code == 422
    assert api.post(url,json=dict(body,expected_plan_hash="0"*64),headers=user).status_code == 409
    ack = api.post(url,json=body,headers=user)
    assert ack.status_code == 202
    command_id = ack.json()["command_id"]
    verify = f"/internal/runs/{ctx['run_id']}/commands/{command_id}/verify"
    proof = {"run_authorization_grant":c["captured"]["secret"]}
    assert api.post(verify,headers=c["service"],json=proof).json()["payload"]["expected_plan_hash"] == body["expected_plan_hash"]
    assert api.post(verify,headers=c["service"],json={"stop_authorization":"x"*32}).status_code == 401
    assert api.post(url,json=body,headers=user).json()["idempotent_replay"]
    assert api.post(url,json=dict(body,approved=False),headers=user).status_code == 409
    view["base_revision"] = str(uuid4())
    assert api.get(run+"/events",headers=user).status_code == 503
    assert not api.get(run,headers=user).json()["agent_available"]


def test_cancel_and_commit_serialize(case):
    api,user = case["api"],case["user"]
    project,run = routes(case)
    _,approval = ready(case)
    with ThreadPoolExecutor(2) as pool:
        commit = pool.submit(api.patch,project+"/files",headers=user,json=approval)
        cancel = pool.submit(api.post,run+"/cancel",headers=user)
    assert (commit.result().status_code,cancel.result().status_code) in {(200,409),(409,202)}


def test_ledger_grants_and_durable_delivery(case, monkeypatch):
    from pathlib import Path
    c = case
    api,user = c["api"],c["user"]
    project,run = routes(c)
    with psycopg.connect(c["db"]["admin_dsn"]) as conn:
        sql = Path(__file__).resolve().parents[2] / "db/tests/final_integration/privileges.sql"
        conn.execute(sql.read_text())
    from app import main
    attempts = []
    def dispatch(ctx,secret,prompt):
        attempts.append(secret)
        if len(attempts)==1:
            raise service.HTTPException(503,"Unavailable")
    monkeypatch.setattr(main,"_dispatch_run",dispatch)
    headers = user | {"Idempotency-Key":str(uuid4())}
    prompt = dict(prompt="Make an item catalogue")
    response = api.post(project+"/runs",headers=headers,json=prompt).json()
    assert not response["dispatched"]
    assert api.post(project+"/runs",headers=headers,json=prompt).json()["idempotent_replay"]
    assert len(attempts)==1
    with runtime_session(USER_A) as conn:
        cid = conn.execute("UPDATE orchestration.integration_commands SET due_at=now() "
                           "WHERE run_id=%s RETURNING id::text",(response["run_id"],)).fetchone()[0]
    with service.plain_session() as conn:
        assert (USER_A,cid) in [(str(actor),str(command)) for actor,command in
                                conn.execute("SELECT * FROM app.integration_due()").fetchall()]
    service.deliver(USER_A,cid,dispatch)
    assert len(set(attempts))==2
    assert api.post(project+"/runs",headers=headers,json=prompt).json()["dispatched"]
    ack = api.post(run+"/cancel",headers=user).json()
    monkeypatch.setattr(service,"agent",lambda path,body:dict(command_id=ack["command_id"],run_id=ack["run_id"],
                        status="applied",cleanup_status="complete",error_code=None))
    service.deliver(USER_A,ack["command_id"],dispatch)
    assert api.get(run,headers=user).json()["cancellation"]["cleanup_status"]=="complete"
