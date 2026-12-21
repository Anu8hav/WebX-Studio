import asyncio
import hashlib
import json
import time
from datetime import datetime,timezone
from uuid import uuid4
from unittest.mock import AsyncMock,patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.build_provider import HttpBuildServiceClient
from app.adapters.models import BuildRequest, BuildResult, BuildProviderError, ProjectManifest, compute_source_hash
from app.main import create_app
from app.settings import Settings
from app.store import RunStore,encode_json
from test_orchestration import _FakeModel

HEADERS = {"X-Internal-Service-Key":"workspace-key"}
RESULT = dict(build_id="build",provider="daytona",passed=True,profile="mock")
EXPIRY = "2099-01-01T00:00:00+00:00"


def settings(tmp_path):
    return Settings(gemini_api_key="",persistence_mode="remote",internal_service_token="workspace-key",
                    build_service_internal_key="build-key",build_provider="http",
                    api_key="debug-only",langsmith_tracing=False,enable_local_preview_runner=False,
                    state_dir=tmp_path,checkpoints_dir=tmp_path/"checkpoints")


def wait_until(get):
    for _ in range(200):
        if result := get():
            return result
        time.sleep(.02)
    pytest.fail("Timed out waiting for mocked effect")


def control(rid,binding,kind,payload):
    return dict(binding,run_id=rid,command_id=str(uuid4()),kind=kind,payload=payload,
                created_at=datetime.now(timezone.utc).isoformat())


def test_dispatch_plan_candidate_and_completed_recovery(tmp_path):
    cfg = settings(tmp_path)
    app = create_app(cfg,model=_FakeModel())
    rid = str(uuid4())
    path = "/internal/runs/"+rid
    binding = dict(project_id=str(uuid4()),base_revision=str(uuid4()))
    proof = "sensitive-assignment-proof"
    request = dict(binding,run_id=rid,run_authorization_grant=proof,prompt="Create an item manager")
    candidate = str(uuid4())
    with TestClient(app,headers=HEADERS) as api:
        rt = app.state.runtime
        p = rt["persistence"]
        p._request = AsyncMock(return_value=dict(binding,status="running",approvals=[]))
        p.get_project_manifest = AsyncMock(return_value=ProjectManifest(**dict(
            project_id=binding["project_id"],revision_id=binding["base_revision"],files=[])))
        p.save_candidate_snapshot = AsyncMock(return_value=candidate)
        build = rt["build_provider"].verify_and_build = AsyncMock(return_value=BuildResult(**RESULT))
        assert api.post("/internal/runs",json=request).status_code == 202
        assert api.post("/internal/runs",json=request).status_code == 202
        assert api.post("/internal/runs",json=dict(request,prompt="Something else")).status_code == 409
        wait_until(lambda:rid not in rt["tasks"])
        p.get_project_manifest.assert_awaited_once()
        assert api.post(path+"/view",json=dict(binding,limit=101)).status_code == 422
        assert api.post(path+"/view",json=dict(binding,base_revision=str(uuid4()))).status_code == 404
        assert api.post(path+"/view",json=binding,headers={"Authorization":"Bearer session"}).status_code == 401
        rt["store"].append_event(rid,"secret","awaiting_plan","secret",{"token":"secret"})
        response = api.post(path+"/view",json=binding)
        assert "secret" not in response.text and proof not in response.text
        view = response.json()
        assert view["phase"] == "awaiting_plan" and view["plan_hash"] == hashlib.sha256(encode_json(view["plan"]).encode()).hexdigest()
        command = control(rid,binding,"plan_approval",dict(approved=True,expected_plan_hash="0"*64))
        p.verify_command = AsyncMock(return_value=command)
        delivery = dict(command_id=command["command_id"])
        assert api.post(path+"/commands",json=delivery).status_code == 409
        command["payload"]["expected_plan_hash"] = view["plan_hash"]
        assert api.post(path+"/commands",json=delivery).status_code == 202
        assert api.post(path+"/commands",json=delivery).status_code == 202
        wait_until(lambda:rid not in rt["tasks"])
        status = path+"/commands/"+command["command_id"]+"/status"
        assert api.post(status,json=binding).json()["status"] == "applied"
        assert api.post(status,json=dict(binding,project_id=str(uuid4()))).status_code == 404
        p.save_candidate_snapshot.assert_awaited_once()
        build.assert_awaited_once()
        safe = api.post(path+"/view",json=binding)
        assert safe.json()["candidate_id"] == candidate and "files" not in safe.json()
        assert safe.json()["phase"] == "awaiting_user_approval"
        assert proof not in str(rt["store"].get_run(rid))
        assert api.get("/v1/runs/"+rid+"/preview").status_code == 403
        receipt = dict(candidate_id=candidate,source_hash=safe.json()["source_hash"],
                       base_revision=binding["base_revision"],revision_id=str(uuid4()))
    app = create_app(cfg,model=_FakeModel())
    with TestClient(app,headers=HEADERS) as api:
        rt = app.state.runtime
        p = rt["persistence"]
        p._request = AsyncMock(return_value=dict(binding,status="completed",approvals=[receipt]))
        p.get_project_manifest = AsyncMock(side_effect=AssertionError)
        assert api.post("/internal/runs",json=request).status_code == 202
        wait_until(lambda:rid not in rt["tasks"])
        assert rt["store"].get_run(rid)["status"] == "approved"
        p.get_project_manifest.assert_not_awaited()
        assert api.post(path+"/commands",json=delivery).status_code == 202
        assert api.post(status,json=binding).json()["status"] == "applied"


def test_preview_and_stop_only_after_proof_loss(tmp_path):
    app = create_app(settings(tmp_path),model=_FakeModel())
    rid = str(uuid4())
    binding = dict(project_id=str(uuid4()),base_revision=str(uuid4()))
    path = "/internal/runs/"+rid
    files = [{"path":"README.md","content":"immutable"}]
    target = dict(candidate_id=str(uuid4()),source_hash=compute_source_hash(files))
    command = control(rid,binding,"preview_start",target)
    command["candidate"] = dict(target,files=files,committed=False,revision_id=None,
                                base_revision=binding["base_revision"],run_id=rid)
    with TestClient(app,headers=HEADERS) as api:
        rt = app.state.runtime
        store = rt["store"]
        store.create_run(rid,binding["project_id"],binding["base_revision"],{},target,"test")
        store.update_run(rid,"awaiting_user_approval",target)
        p = rt["persistence"]
        p._credentials[rid] = dict(binding,proof="in-memory-proof")
        p._request = AsyncMock(return_value=command)
        provider = rt["build_provider"]
        async def preview(action,run,**kwargs):
            assert run == rid
            if action == "start":
                assert kwargs["key"] == command["command_id"]
                assert kwargs["source"]["files"] == files
            if action == "url":
                return {"preview_url":"https://example.test/signed"}
            return {"status":"running","sandbox_id":"private","port":1234,"expires_at":EXPIRY}
        provider.preview = AsyncMock(side_effect=preview)
        delivery = dict(command_id=command["command_id"])
        command["candidate"]["files"] = []
        assert api.post(path+"/commands",json=delivery).status_code == 409
        command["candidate"]["files"] = files
        assert api.post(path+"/commands",json=delivery).status_code == 202
        wait_until(lambda:store.command(delivery["command_id"])["status"]=="applied")
        body = binding | target
        response = api.post(path+"/preview/status",json=body)
        assert response.json()["status"] == "running" and "private" not in response.text
        assert api.post(path+"/preview/url",json=dict(body,source_hash="0"*64)).status_code == 409
        assert api.post(path+"/preview/url",json=body).headers["cache-control"] == "no-store"
        provider.preview.side_effect = None
        provider.preview.return_value = dict(status="running",sandbox_id="wrong",expires_at=EXPIRY)
        assert api.post(path+"/preview/url",json=body).status_code == 503
        provider.preview.side_effect = preview
        p.forget_run(rid)
        key,_ = store.build_operation(BuildRequest(**dict(run_id=rid,source_hash=target["source_hash"],
            project_id=binding["project_id"],revision_id=binding["base_revision"])),0)
        provider.cancel = AsyncMock(side_effect=[False,True])
        cancel = control(rid,binding,"cancel",{})
        p._request.return_value = cancel
        cid = cancel["command_id"]
        assert api.post(path+"/commands",json={"command_id":cid}).status_code == 401
        stop = dict(command_id=cid,stop_authorization="x"*32)
        assert api.post(path+"/commands",json=stop).status_code == 202
        wait_until(lambda:store.command(cid)["cleanup_status"]=="failed")
        assert api.post(path+"/commands",json=stop).status_code == 202
        wait_until(lambda:store.command(cid)["cleanup_status"]=="complete")
        assert store.get_run(rid)["status"] == "cancelled"
        provider.cancel.assert_awaited_with(rid,key)
        assert "x"*32 not in str(store.command(cid))
        assert api.post(path+"/preview/url",json=body).status_code == 409


@pytest.mark.parametrize("first",["completed","queued","timeout","timed_out","cancelled"])
def test_build_contract_and_restart(tmp_path,first):
    cfg = settings(tmp_path)
    requests = []
    req = BuildRequest(project_id="p",revision_id="b",run_id="r",source_hash="h")
    def handle(request):
        requests.append(request)
        assert request.headers["X-Internal-Service-Key"] == "build-key"
        key = requests[0].headers["Idempotency-Key"]
        if request.method == "POST":
            assert request.url.path == "/builds" and json.loads(request.content) == req.model_dump()
            if first == "completed":
                return httpx.Response(200,json=RESULT)
            if first == "timeout":
                raise httpx.ReadTimeout("Unknown")
            state = first
        else:
            assert request.url.path == "/builds/operations/"+key
            state = "completed"
        return httpx.Response(202 if request.method=="POST" else 200,json=dict(
            operation_id=key,run_id="r",status=state,deadline_at=EXPIRY,cleanup_status="complete",
            result=RESULT if state != "queued" else None))
    original = httpx.AsyncClient
    async def run():
        with patch("app.adapters.build_provider.httpx.AsyncClient",side_effect=lambda **kw:original(
                **kw,transport=httpx.MockTransport(handle))):
            for _ in range(2):
                provider = HttpBuildServiceClient(cfg)
                provider.store = RunStore(cfg.database_path)
                if first in ("timed_out","cancelled"):
                    with pytest.raises(BuildProviderError):
                        await provider.verify_and_build(req)
                    break
                assert (await provider.verify_and_build(req)).passed
            assert sum(r.method=="POST" for r in requests)==1
    asyncio.run(run())


def test_revise_then_reject_without_generation(tmp_path):
    cfg = settings(tmp_path)
    app = create_app(cfg,model=_FakeModel())
    rid = str(uuid4())
    path = "/internal/runs/"+rid
    binding = dict(project_id=str(uuid4()),base_revision=str(uuid4()))
    request = dict(binding,run_id=rid,run_authorization_grant="x"*32,prompt="Create an item manager")
    with TestClient(app,headers=HEADERS) as api:
        rt = app.state.runtime
        p = rt["persistence"]
        p._request = AsyncMock(return_value=dict(binding,status="running",approvals=[]))
        p.get_project_manifest = AsyncMock(return_value=ProjectManifest(
            project_id=binding["project_id"],revision_id=binding["base_revision"],files=[]))
        p.save_candidate_snapshot = AsyncMock()
        assert api.post("/internal/runs",json=request).status_code == 202
        hashes = []
        for revise in (True,False):
            wait_until(lambda:rid not in rt["tasks"])
            view = api.post(path+"/view",json=binding).json()
            hashes.append(view["plan_hash"])
            command = control(rid,binding,"plan_approval",dict(
                approved=False,revise=revise,expected_plan_hash=hashes[-1],feedback="Add an extra page"))
            p.verify_command = AsyncMock(return_value=command)
            cid = command["command_id"]
            assert api.post(path+"/commands",json=dict(command_id=cid)).status_code == 202
            wait_until(lambda:cid not in rt["command_tasks"])
            assert rt["store"].command(cid)["status"]=="applied"
        assert hashes[0] != hashes[1]
        assert api.post(path+"/view",json=binding).json()["phase"]=="rejected"
        assert p._request.await_args.kwargs["json"]["status"] == "cancelled"
        p.save_candidate_snapshot.assert_not_awaited()


def test_preview_adapter_never_contacts_generated_origin(tmp_path):
    seen = []
    rid,cid = str(uuid4()),str(uuid4())
    target = dict(project_id=str(uuid4()),candidate_id=str(uuid4()),source_hash="e"*64,files=[])
    def handle(request):
        seen.append(request.url.path)
        assert request.url.host == "build.test"
        assert request.headers["X-Internal-Service-Key"] == "build-key"
        assert "Authorization" not in request.headers and "X-Delegation" not in request.headers
        if request.url.path == "/preview/start":
            assert json.loads(request.content) == dict(target,run_id=rid)
            assert request.headers["Idempotency-Key"] == cid
            if len(seen)==1:
                return httpx.Response(503)
            return httpx.Response(200,json=dict(status="running",sandbox_id="sandbox",port=3000,expires_at=EXPIRY))
        return httpx.Response(200,json=dict(preview_url="https://generated.test/signed"))
    original = httpx.AsyncClient
    async def run():
        provider = HttpBuildServiceClient(settings(tmp_path))
        provider.base_url = "https://build.test"
        with patch("app.adapters.build_provider.httpx.AsyncClient",side_effect=lambda **kw:original(
                **kw,transport=httpx.MockTransport(handle))):
            await provider.preview("start",rid,key=cid,source=target)
            assert (await provider.preview("url",rid))["preview_url"] == "https://generated.test/signed"
        assert seen == ["/preview/start","/preview/start","/preview/url"]
    asyncio.run(run())
