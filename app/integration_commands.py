"""Private Workspace projection and durable, proof-verified controls."""
import asyncio
import hashlib
from weakref import WeakValueDictionary
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import Field

from app.adapters.models import PersistenceError, RevisionConflictError, compute_source_hash
from app.adapters.persistence import WorkspaceUnavailable
from app.schemas import ArchitectureContract, PlanApprovalBody, StrictModel
from app.store import encode_json

PHASES = {"queued","planning","awaiting_plan","generating","verifying","repairing",
          "quality_review","awaiting_user_approval","approved","rejected","failed","cancelled"}
STAGES = {"run","architecture","supervisor","architect","plan_approval","code_generation","testing","repair",
          "code_quality","human_review","generator","tester","quality_review"}
STOP = {"preview_stop","cancel"}


class Binding(StrictModel):
    project_id: UUID
    base_revision: UUID


class ViewRequest(Binding):
    after: int = Field(default=0, ge=0, le=2**63-1, strict=True)
    limit: int = Field(default=100, ge=1, le=100, strict=True)


class Delivery(StrictModel):
    command_id: UUID
    stop_authorization: str = Field(default="", min_length=20, max_length=500, repr=False)


class Preview(Binding):
    candidate_id: UUID
    source_hash: str = Field(pattern="^[0-9a-f]{64}$")


def match(row, body):
    if not row or any(row[k] != str(getattr(body,k)) for k in ("project_id","base_revision")):
        raise HTTPException(404,"Resource unavailable")


def phase(value):
    value = {"testing":"verifying","awaiting_review":"awaiting_user_approval"}.get(value,value)
    return value if value in PHASES else None


def plan_view(run):
    plan = run["state"].get("plan")
    if not plan:
        return None,None
    ArchitectureContract.model_validate(plan)
    return plan,hashlib.sha256(encode_json(plan).encode()).hexdigest()


def project_view(store, run_id, body):
    run = store.get_run(run_id)
    match(run,body)
    state = run["state"]
    plan,plan_hash = plan_view(run)
    events = []
    after = body.after
    for item in store.get_events(run_id,after,body.limit):
        event_phase = phase(item["state"])
        if not event_phase:
            raise HTTPException(503,"Unrecognized progress state")
        after = item["sequence"]
        events.append(dict(run_id=run_id,sequence=after,state=event_phase,
                           stage=item["stage"] if item["stage"] in STAGES else "run",
                           timestamp=datetime.fromisoformat(item["timestamp"]),metadata={},
                           message=event_phase.replace("_"," ").capitalize()))
    verified = state.get("verification") or {}
    reviewed = state.get("quality_review") or {}
    return dict(project_id=run["project_id"],base_revision=run["base_revision"],phase=phase(run["status"]),
                plan=plan,plan_hash=plan_hash,candidate_id=state.get("candidate_id") or None,
                source_hash=state.get("source_hash") or None,
                verification={"passed":verified["passed"]} if type(verified.get("passed")) is bool else None,
                quality_review={"finding_count":len(reviewed["findings"])} if "findings" in reviewed else None,
                events=events,next_after=after)


def candidate_files(command):
    candidate = command["candidate"]
    if (any(candidate[k] != command[k] for k in ("run_id","base_revision"))
            or any(candidate[k] != command["payload"][k] for k in ("candidate_id","source_hash"))
            or candidate["committed"] != bool(candidate["revision_id"])):
        raise ValueError
    files = [{"path":f["path"],"content":f["content"]} for f in candidate["files"]]
    if not files or compute_source_hash(files) != candidate["source_hash"]:
        raise ValueError
    return files


def routes(runtime, verify_key, launch, execute_graph):
    router = APIRouter(prefix="/internal/runs/{run_id}", dependencies=[Depends(verify_key)])
    locks = WeakValueDictionary()
    jobs = runtime["command_tasks"] = {}
    previews = WeakValueDictionary()

    @router.post("/view")
    async def view(run_id: UUID, body: ViewRequest):
        return project_view(runtime["store"],str(run_id),body)

    @router.post("/commands/{command_id}/status")
    async def status(run_id: UUID, command_id: UUID, body: Binding):
        row = runtime["store"].command(str(command_id))
        match(row,body)
        if row["run_id"] != str(run_id):
            raise HTTPException(404,"Command unavailable")
        if row["kind"] == "plan_approval" and row["status"] == "pending":
            # A crash can occur between the graph checkpoint and the SQLite acknowledgement.
            snapshot = await runtime["graph"].aget_state({"configurable":{"thread_id":str(run_id)}})
            # Matching ID proves plan application is durable before generation finishes.
            if snapshot.values.get("plan_command_id") == str(command_id):
                runtime["store"].command_status(str(command_id),"applied")
                row = runtime["store"].command(str(command_id))
        return {k:row[k] for k in ("command_id","run_id","status","error_code","cleanup_status")}

    async def cleanup(run_id, kind):
        provider = runtime["build_provider"]
        store = runtime["store"]
        if kind == "cancel":
            task = runtime["tasks"].get(run_id)
            if task:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
            run = store.get_run(run_id)
            if run and run["status"] not in {"approved","rejected","cancelled","failed"}:
                store.update_run(run_id,"cancelled",dict(run["state"],status="cancelled"))
            runtime["persistence"].forget_run(run_id)
        if provider.mode != "http":
            return True
        requests = [provider.preview("stop",run_id)]
        if kind == "cancel":
            requests.extend(provider.cancel(run_id,key) for key in store.operation_ids(run_id))
        results = await asyncio.gather(*requests,return_exceptions=True)
        return all(not isinstance(r,BaseException) and bool(r) for r in results)

    async def effect(command, files):
        cid,rid,kind = command["command_id"],command["run_id"],command["kind"]
        store = runtime["store"]
        try:
            async with previews.setdefault(rid,asyncio.Lock()):
                latest = store.latest_preview(rid)
                if latest["command_id"] != cid:
                    store.command_status(cid,"failed","complete","superseded")
                    return
                if kind == "preview_start":
                    source = dict(command["payload"],project_id=command["project_id"],files=files)
                    meta = await runtime["build_provider"].preview("start",rid,key=cid,source=source)
                    store.bind_preview(cid,meta["sandbox_id"])
                elif not await cleanup(rid,kind):
                    raise RuntimeError
            store.command_status(cid,"applied")
        except Exception:
            store.command_status(cid,"failed","failed" if kind in STOP else "complete","operation_failed")
        finally:
            jobs.pop(cid,None)

    async def resume(run_id, cid, decision):
        store = runtime["store"]
        try:
            await execute_graph(run_id,decision=dict(decision,command_id=cid))
            # Generation failure must not undo an already durable plan decision.
            snapshot = await runtime["graph"].aget_state({"configurable":{"thread_id":run_id}})
            if store.command(cid)["status"] == "applied" or snapshot.values.get("plan_command_id") == cid:
                store.command_status(cid,"applied")
            else:
                store.command_status(cid,"failed","complete","resume_failed")
        finally:
            jobs.pop(cid,None)

    @router.post("/commands",status_code=202)
    async def deliver(run_id: UUID, body: Delivery):
        rid,cid = str(run_id),str(body.command_id)
        ack = dict(command_id=cid,run_id=rid,status="accepted")
        async with locks.setdefault(rid,asyncio.Lock()):
            store = runtime["store"]
            old = store.command(cid)
            if old:
                if old["run_id"] != rid:
                    raise HTTPException(404,"Command unavailable")
                if (cid in jobs or old["status"] == "applied"
                        or (old["status"] == "failed" and old["kind"] not in STOP)):
                    return ack
            try:
                command = await runtime["persistence"].verify_command(rid,cid,body.stop_authorization)
            except WorkspaceUnavailable:
                raise HTTPException(503,"Workspace unavailable") from None
            except RevisionConflictError:
                raise HTTPException(409,"Command conflict") from None
            except PersistenceError:
                raise HTTPException(401,"Command proof unavailable") from None
            run = store.get_run(rid)
            kind = command.get("kind")
            if (command.get("command_id") != cid or command.get("run_id") != rid
                    or kind not in STOP | {"preview_start","plan_approval"}
                    or (body.stop_authorization and kind not in STOP)):
                raise HTTPException(409,"Command binding mismatch")
            if old and any(old[k] != command[k] for k in ("project_id","base_revision","kind")):
                raise HTTPException(409,"Command changed")
            if run or kind not in STOP:
                match(run,Binding(project_id=command["project_id"],base_revision=command["base_revision"]))
            files = None
            payload = command["payload"]
            if kind == "plan_approval":
                if old:
                    snapshot = await runtime["graph"].aget_state({"configurable":{"thread_id":rid}})
                    if snapshot.values.get("plan_command_id") == cid:
                        store.command_status(cid,"applied")
                        return ack
                if rid in runtime["tasks"]:
                    raise HTTPException(503,"Graph busy")
                if (run["status"] != "awaiting_plan" or not payload.get("expected_plan_hash")
                        or payload["expected_plan_hash"] != plan_view(run)[1]):
                    raise HTTPException(409,"Plan changed")
                decision = PlanApprovalBody.model_validate(
                    {k:v for k,v in payload.items() if k != "expected_plan_hash"}).model_dump(mode="json")
                if decision["approved"] and decision["revise"]:
                    raise HTTPException(409,"Invalid decision")
            elif kind == "preview_start":
                if runtime["build_provider"].mode != "http":
                    raise HTTPException(503,"Remote preview unavailable")
                try:
                    Preview(project_id=command["project_id"],base_revision=command["base_revision"],**payload)
                    files = candidate_files(command)
                except (KeyError,ValueError,TypeError):
                    raise HTTPException(409,"Candidate mismatch") from None
            if not old:
                store.record_command(command)
            if kind == "plan_approval":
                try:
                    await runtime["persistence"].run_state(rid,"running")
                except WorkspaceUnavailable:
                    raise HTTPException(503,"Workspace unavailable") from None
                except RevisionConflictError:
                    store.command_status(cid,"failed","complete","inactive")
                    raise HTTPException(409,"Inactive run") from None
                except PersistenceError:
                    raise HTTPException(401,"Assignment unavailable") from None
                launch(rid,lambda:resume(rid,cid,decision))
                jobs[cid] = runtime["tasks"][rid]
            else:
                store.command_status(cid,"pending","pending")
                jobs[cid] = asyncio.create_task(effect(command,files))
            return ack

    async def preview(rid, body, url=False):
        store = runtime["store"]
        match(store.get_run(rid),body)
        row = store.latest_preview(rid)
        result = dict(run_id=rid,candidate_id=str(body.candidate_id),source_hash=body.source_hash,
                      status="not_started",expires_at=None,error_code=None)
        if row:
            match(row,body)
            if row["kind"] == "cancel" or any(row[k] != result[k] for k in ("candidate_id","source_hash")):
                raise HTTPException(409,"Preview binding mismatch")
            if row["status"] == "pending":
                result["status"] = "starting" if row["kind"] == "preview_start" else "stopping"
            elif row["status"] == "failed":
                result.update(status="failed",error_code="preview_failed")
            elif row["kind"] == "preview_stop":
                result["status"] = "stopped"
            else:
                provider = runtime["build_provider"]
                try:
                    data = await provider.preview("status",rid)
                    if data["status"] not in {"not_started","starting","running","stopping","stopped","expired","failed"}:
                        raise ValueError
                    if data["status"] == "running" and (not row["sandbox_id"] or data.get("sandbox_id") != row["sandbox_id"]):
                        raise ValueError
                    if any(data.get(k,row[k]) != row[k] for k in ("project_id","candidate_id","source_hash","run_id")):
                        raise ValueError
                    result["status"] = data["status"]
                    if data.get("expires_at"):
                        result["expires_at"] = datetime.fromisoformat(data["expires_at"]).isoformat()
                    if result["status"] == "running":
                        expiry = datetime.fromisoformat(result["expires_at"])
                        if expiry <= datetime.now(timezone.utc):
                            result["status"] = "expired"
                        elif url:
                            link = await provider.preview("url",rid)
                            if store.latest_preview(rid)["command_id"] != row["command_id"]:
                                raise ValueError
                            return JSONResponse(link,headers={"Cache-Control":"no-store"})
                except Exception:
                    raise HTTPException(503,"Preview unavailable") from None
        if url:
            raise HTTPException(409,"Preview unavailable")
        return result

    @router.post("/preview/status")
    async def preview_status(run_id: UUID, body: Preview):
        return await preview(str(run_id),body)

    @router.post("/preview/url")
    async def preview_url(run_id: UUID, body: Preview):
        return await preview(str(run_id),body,True)

    return router
