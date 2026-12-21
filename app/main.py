from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, AsyncIterator, Callable, Coroutine

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app import prompts, integration_commands
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.adapters import (
    RedactedTracer,
    compute_source_hash,
    create_build_provider,
    create_persistence_adapter,
)
from app.adapters.persistence import active_remote_run, WorkspaceUnavailable
from app.adapters.models import PersistenceError
from pydantic import Field
from app.checkpoints import BatchCheckpointStore
from app.compliance import get_policy_pack_catalog, resolve_compliance_profile
from app.graph import build_graph, resume_graph
from app.llm_router import create_router
from app.model import ModelServiceError
from app.preview_runtime import LocalPreviewManager, PreviewRuntimeError
from app.policy import (
    ALLOWED_NPM_DEPENDENCIES,
    ALLOWED_PYTHON_DEPENDENCIES,
    ALLOWED_ROOTS,
    ALLOWED_ROOT_FILES,
    unsupported_stack_message,
    unsupported_stack_requested,
)
from app.schemas import (
    CandidateReviewBody,
    PlanApprovalBody,
    RunAcceptedResponse,
    RunRequest,
    SUPPORTED_STACK,
)
from app.settings import Settings
from app.store import RunStore
from app.zip_export import build_zip_bytes

logger = logging.getLogger("site_studio_orchestrator")
_TERMINAL_STATES = {"approved", "rejected", "failed", "cancelled"}
_ROOT_DIR = Path(__file__).resolve().parent.parent
_DOCS_DIR = _ROOT_DIR / "docs"
_BENCHMARK_PATH = _ROOT_DIR / "benchmark" / "tasks.json"

_DOC_REGISTRY = [
    ("testing-and-preview", "Step-by-Step Testing & Live Preview (No Docker)", "STEP_BY_STEP_TESTING_AND_LIVE_PREVIEW.md"),
    ("orchestration-status", "AI Orchestration Architecture & Status", "AI_ORCHESTRATION_STATUS_AND_ARCHITECTURE.md"),
    ("integration-contract", "Service Integration Contract (Team)", "SERVICE_INTEGRATION_CONTRACT.md"),
    ("end-to-end-playbook", "End-to-End Playbook (Start Here)", "END_TO_END_PLAYBOOK.md"),
    ("complete-local-guide", "Complete Local Setup & Files", "COMPLETE_LOCAL_GUIDE.md"),
    ("workflow-walkthrough", "Step-by-Step Workflow", "WORKFLOW_WALKTHROUGH.md"),
    ("local-ollama", "Local Ollama (qwen2.5-coder:7b)", "LOCAL_OLLAMA_SETUP.md"),
    ("live-preview", "Live Preview & Docker Guide", "LIVE_PREVIEW_ARCHITECTURE.md"),
]


class AssignedRunRequest(RunRequest):
    run_id: uuid.UUID
    run_authorization_grant: str = Field(min_length=20, max_length=500, repr=False)


def _plain_state(graph_result: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in graph_result.items() if key != "__interrupt__"}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "site-studio-app"


def create_app(
    settings: Settings | None = None,
    model: Any | None = None,
    store: RunStore | None = None,
) -> FastAPI:
    config = settings or Settings()
    runtime: dict[str, Any] = {"tasks": {}, "shutting_down": False}

    async def verify_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if config.api_key and not hmac.compare_digest(x_api_key or "", config.api_key):
            raise HTTPException(status_code=401, detail="Invalid or missing API key")

    async def progress(
        run_id: str,
        stage: str,
        status: str,
        message: str,
        metadata: dict[str, str | int | bool] | None = None,
    ) -> None:
        runtime["store"].append_event(run_id, stage, status, message, metadata)

    async def execute_graph(
        run_id: str,
        initial_state: dict[str, Any] | None = None,
        decision: dict[str, Any] | None = None,
        recover: bool = False,
    ) -> None:
        context_token = active_remote_run.set(run_id)
        try:
            run = runtime["store"].get_run(run_id)
            if run is None:
                raise RuntimeError("Run record disappeared before graph execution")
            # Active execution timeout per invocation: human wait time at Gate 1/2
            # MUST NOT consume the agent execution budget.
            remaining_seconds = float(config.max_run_duration_seconds)

            if decision is not None:
                result = await asyncio.wait_for(
                    resume_graph(runtime["graph"], run_id, decision),
                    timeout=remaining_seconds,
                )
            elif recover:
                cfg = {"configurable": {"thread_id": run_id}}
                snapshot = await runtime["graph"].aget_state(cfg)
                recover_input = None if (snapshot and snapshot.values) else (run.get("state") or initial_state)
                if recover_input is None and not (snapshot and snapshot.values):
                    raise RuntimeError("No checkpoint or saved state available to recover run")
                result = await asyncio.wait_for(
                    runtime["graph"].ainvoke(recover_input, config=cfg),
                    timeout=remaining_seconds,
                )
            else:
                result = await asyncio.wait_for(
                    runtime["graph"].ainvoke(
                        initial_state,
                        config={"configurable": {"thread_id": run_id}},
                    ),
                    timeout=remaining_seconds,
                )

            result = _plain_state(result)
            run_status = result.get("status", "failed")
            runtime["store"].update_run(run_id, run_status, result)
            if run_status not in {"awaiting_plan", "awaiting_review", "awaiting_user_approval"} | _TERMINAL_STATES:
                await progress(
                    run_id,
                    "run",
                    "failed",
                    "Run ended in an unexpected state and was stopped.",
                )
        except asyncio.CancelledError:
            if not runtime.get("shutting_down"):
                await progress(run_id, "run", "cancelled", "Run cancellation was requested.")
            raise
        except TimeoutError:
            current = runtime["store"].get_run(run_id)
            run_state = current["state"] if current else {}
            run_state["error_category"] = "run_time_budget_exhausted"
            runtime["store"].update_run(run_id, "failed", run_state)
            await progress(run_id, "run", "failed", "Run time budget was exhausted.")
        except Exception as exc:
            logger.error("Run %s failed (%s)", run_id, type(exc).__name__)
            current = runtime["store"].get_run(run_id)
            run_state = current["state"] if current else {}
            failure_message = "Run failed. Check model connectivity or service diagnostics."
            if config.persistence_mode != "remote" and isinstance(exc, (ModelServiceError, ValueError)):
                failure_message = str(exc)
                run_state["error_detail"] = failure_message
            run_state["error_type"] = type(exc).__name__
            run_state["status"] = "failed"
            run_state["error_category"] = (
                "model_unavailable" if isinstance(exc, ModelServiceError) else "orchestration_error"
            )
            runtime["store"].update_run(run_id, "failed", run_state)
            await progress(run_id, "run", "failed", failure_message)
        finally:
            if config.persistence_mode == "remote":
                current = runtime["store"].get_run(run_id)
                final_status = (current or {}).get("status")
                if final_status in {"failed", "rejected"}:
                    try:
                        await runtime["persistence"].run_state(run_id, "failed" if final_status == "failed" else "cancelled")
                    except PersistenceError:
                        logger.warning("Workspace run termination notification failed")
                if final_status in _TERMINAL_STATES:
                    runtime["persistence"].forget_run(run_id)
            active_remote_run.reset(context_token)
            runtime["tasks"].pop(run_id, None)

    def launch(run_id: str, coro_factory: Callable[[], Coroutine[Any, Any, None]]) -> None:
        current_task = runtime["tasks"].get(run_id)
        if current_task and not current_task.done():
            raise HTTPException(status_code=409, detail="This run is already processing")
        if len(runtime["tasks"]) >= config.max_runs_per_process:
            raise HTTPException(status_code=429, detail="Run capacity is currently full")
        runtime["tasks"][run_id] = asyncio.create_task(coro_factory())

    async def launch_resume(run_id: str, decision: dict[str, Any]) -> None:
        current_task = runtime["tasks"].get(run_id)
        if current_task and not current_task.done():
            await current_task
        launch(run_id, lambda: execute_graph(run_id, decision=decision))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        config.state_dir.mkdir(parents=True, exist_ok=True)
        config.checkpoints_dir.mkdir(parents=True, exist_ok=True)
        config.validate()
        active_store = store or RunStore(config.database_path)
        active_checkpoints = BatchCheckpointStore(config.checkpoints_dir)
        active_persistence = create_persistence_adapter(config, active_store, active_checkpoints)
        active_build_provider = create_build_provider(config)
        if active_build_provider.mode == "http":
            active_build_provider.store = active_store
        active_tracer = RedactedTracer(config)
        active_preview_manager = LocalPreviewManager(
            previews_root=config.previews_dir,
            enabled=config.enable_local_preview_runner and config.persistence_mode != "remote",
            database_url_override=config.preview_database_url,
            startup_timeout_seconds=config.preview_startup_timeout_seconds,
        )
        active_model = create_router(config, local_model=model) if model is None or not hasattr(model, "invoke_gemini_with_resilience") else model
        runtime["store"] = active_store
        runtime["model"] = active_model
        runtime["checkpoint_store"] = active_checkpoints
        runtime["persistence"] = active_persistence
        runtime["build_provider"] = active_build_provider
        runtime["tracer"] = active_tracer
        runtime["preview_manager"] = active_preview_manager
        async with AsyncSqliteSaver.from_conn_string(str(config.checkpoint_path)) as checkpointer:
            runtime["graph"] = build_graph(
                active_model,
                progress,
                config.max_repairs,
                checkpointer,
                checkpoint_store=active_checkpoints,
                build_provider=active_build_provider,
                tracer=active_tracer,
                persistence=active_persistence,
            )
            for recoverable in active_store.recoverable_runs():
                if config.persistence_mode == "remote":
                    # A verified Workspace redispatch must restore in-memory credentials.
                    continue
                run_id = recoverable["run_id"]
                runtime["tasks"][run_id] = asyncio.create_task(
                    execute_graph(run_id, recover=True)
                )
            yield
            runtime["shutting_down"] = True
            tasks = set(runtime["tasks"].values()) | set(runtime["command_tasks"].values())
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            await active_preview_manager.stop_all()

    application = FastAPI(
        title="Site Studio Agent Orchestrator",
        version="0.3.1",
        description="Qwen + Gemini six-agent orchestration for Vue.js 3 (TS) + FastAPI + PostgreSQL.",
        lifespan=lifespan,
    )
    application.state.runtime = runtime
    application.state.settings = config

    async def verify_workspace_key(x_internal_service_key: str | None = Header(default=None)):
        if (config.persistence_mode != "remote" or not config.internal_service_token
                or not hmac.compare_digest(x_internal_service_key or "", config.internal_service_token)):
            raise HTTPException(401, detail="Unauthorized")

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Invalid request"},status_code=422)

    @application.middleware("http")
    async def isolate_remote(request: Request, call_next):
        path = request.url.path
        if path.startswith("/internal/") and any(k in request.headers for k in ("authorization","x-delegation","x-api-key")):
            return JSONResponse({"detail":"Mixed credentials"},status_code=401)
        if config.persistence_mode == "remote" and path.startswith("/v1/runs/"):
            if "/preview" in path or path.endswith(("/cancel","/resume")):
                return JSONResponse({"detail":"Use Workspace controls"},status_code=403)
        return await call_next(request)

    application.include_router(integration_commands.routes(runtime,verify_workspace_key,launch,execute_graph))
    dispatch_lock = asyncio.Lock()

    async def finalize_workspace_approval(run_id):
        task = runtime["tasks"].get(run_id)
        if task and not task.done():
            await task
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(404, detail="Run not found")
        if run["status"] == "approved":
            return
        if run["status"] != "awaiting_user_approval":
            raise HTTPException(409, detail="Run is not awaiting user approval")
        state = run["state"]
        try:
            await runtime["persistence"].approved_revision(run_id, state["candidate_id"], state["source_hash"])
        except PersistenceError:
            raise HTTPException(409, detail="Workspace approval receipt or redispatch required") from None
        await launch_resume(run_id, {"approved": True})

    @application.post("/internal/runs/{run_id}/approval", status_code=202,
                       dependencies=[Depends(verify_workspace_key)])
    async def workspace_approval_callback(run_id: uuid.UUID):
        await finalize_workspace_approval(str(run_id))
        return {"run_id": str(run_id), "status": "accepted"}

    @application.post("/internal/runs", status_code=202,dependencies=[Depends(verify_workspace_key)])
    async def accept_assigned_run(payload: AssignedRunRequest):
        async with dispatch_lock:
            return await assign(payload)

    async def assign(payload):
        run_id = str(payload.run_id)
        safe_request = payload.model_dump(mode="json", exclude={"run_authorization_grant", "run_id"})
        existing = runtime["store"].get_run(run_id)
        if unsupported_stack_requested(payload.prompt):
            raise HTTPException(422,detail=unsupported_stack_message())
        if existing and existing["request"] != safe_request:
            raise HTTPException(409,"Run request changed")
        try:
            authorized = await runtime["persistence"].bind_run(
                run_id, payload.project_id, payload.base_revision, payload.run_authorization_grant)
        except WorkspaceUnavailable:
            raise HTTPException(503, detail="Workspace unavailable") from None
        except PersistenceError:
            raise HTTPException(401, detail="Workspace assignment rejected") from None
        initial_state = {
            "run_id": run_id, "project_id": payload.project_id, "base_revision": payload.base_revision,
            "prompt": payload.prompt, "stack": SUPPORTED_STACK,
            "compliance_profile": resolve_compliance_profile(payload.prompt, payload.compliance_region),
            "status": "queued", "repair_count": 0, "plan_approved": False, "review_approved": False,
            "export_eligible": False,
        }
        status = authorized["status"]
        if status not in {"pending","running","completed","awaiting_user_approval"}:
            runtime["persistence"].forget_run(run_id)
            raise HTTPException(409,"Inactive run")
        if existing is None:
            runtime["store"].create_run(run_id,payload.project_id,payload.base_revision,
                                        safe_request,initial_state,"workspace:"+run_id)
        if status == "completed":
            receipts = [r for r in authorized.get("approvals",[]) if r["base_revision"] == payload.base_revision]
            if len(receipts) != 1 or not receipts[0].get("revision_id"):
                raise HTTPException(409,"Exact approval receipt required")
            receipt = receipts[0]
            state = existing["state"] if existing else initial_state
            if existing and existing["status"] in {"awaiting_user_approval","approved"} and any(
                    state.get(k) != receipt[k] for k in ("candidate_id","source_hash")):
                raise HTTPException(409,"Approval mismatch")
            if existing and existing["status"] == "awaiting_user_approval":
                snapshot = await runtime["graph"].aget_state({"configurable":{"thread_id":run_id}})
                if snapshot.values and "candidate_review" in snapshot.next:
                    await finalize_workspace_approval(run_id)
                    task = runtime["tasks"].get(run_id)
                    if task:
                        await task
                    # The approval callback forgets the proof. A completed redispatch
                    # independently restores read-only authority for preview.
                    await runtime["persistence"].bind_run(
                        run_id,payload.project_id,payload.base_revision,payload.run_authorization_grant)
                    return {"run_id":run_id,"status":status}
            if not existing or existing["status"] != "approved":
                initial_state.update(status="approved",candidate_id=receipt["candidate_id"],
                    source_hash=receipt["source_hash"],approved_source_hash=receipt["source_hash"],
                    committed_revision=receipt["revision_id"],review_approved=True)
                runtime["store"].update_run(run_id,"approved",initial_state)
        elif status in {"pending","running"} and run_id not in runtime["tasks"]:
            if existing and existing["status"] in _TERMINAL_STATES:
                raise HTTPException(409,"Run already ended")
            await runtime["persistence"].run_state(run_id,"running")
            if existing is None:
                launch(run_id,lambda:execute_graph(run_id,initial_state=initial_state))
            elif existing["status"] not in {"awaiting_plan","awaiting_user_approval"} or not existing["state"].get("plan"):
                launch(run_id,lambda:execute_graph(run_id,recover=True))
        elif status == "awaiting_user_approval" and run_id not in runtime["tasks"]:
            snapshot = await runtime["graph"].aget_state({"configurable":{"thread_id":run_id}})
            if snapshot.values and "candidate_review" in snapshot.next:
                runtime["store"].update_run(run_id,status,dict(snapshot.values,status=status))
        return {"run_id":run_id,"status":status}

    @application.get("/health")
    async def health(response: Response) -> dict[str, Any]:
        if not runtime.get("graph"):
            response.status_code = 503
            return {"status": "starting"}
        active_model = runtime["model"]
        return {
            "status": "ok",
            "stack": SUPPORTED_STACK,
            "service": "agent-orchestrator",
            "port": config.app_port,
            "persistence_mode": config.persistence_mode,
            "build_provider": config.build_provider,
            "model_mode": getattr(active_model, "mode", "custom"),
            "model_name": getattr(active_model, "model_name", config.local_model),
            "local_model": getattr(getattr(active_model, "local_model", None), "model_name", config.local_model),
            "gemini_configured": bool(config.gemini_api_key),
            "gemini_coding_model": config.gemini_coding_model if config.gemini_api_key else None,
            "api_key_required": bool(config.api_key),
        }

    @application.get("/v1/integration/health", dependencies=[Depends(verify_api_key)])
    async def integration_health() -> dict[str, Any]:
        persistence_status: dict[str, Any]
        build_status: dict[str, Any]
        try:
            persistence_status = await runtime["persistence"].healthcheck()
        except Exception as exc:
            persistence_status = {"mode": config.persistence_mode, "status": "error", "detail": str(exc)}
        try:
            build_status = await runtime["build_provider"].healthcheck()
        except Exception as exc:
            build_status = {"provider": config.build_provider, "status": "error", "detail": str(exc)}
        return {
            "persistence": persistence_status,
            "build_provider": build_status,
            "workspace_service_url": config.workspace_service_url,
            "build_service_url": config.build_service_url,
            "langsmith_enabled": bool(config.langsmith_tracing and config.langsmith_api_key),
        }

    @application.get("/v1/meta", dependencies=[Depends(verify_api_key)])
    async def get_meta() -> dict[str, Any]:
        active_model = runtime["model"]
        return {
            "stack": SUPPORTED_STACK,
            "stack_label": "Vue.js 3 (Vite + TS) + FastAPI + PostgreSQL",
            "persistence_mode": config.persistence_mode,
            "build_provider": config.build_provider,
            "model_mode": getattr(active_model, "mode", "custom"),
            "model_name": getattr(active_model, "model_name", config.local_model),
            "ollama_model": config.local_model if config.qwen_provider == "ollama" else None,
            "local_model": getattr(getattr(active_model, "local_model", None), "model_name", config.local_model),
            "ollama_configured": config.qwen_provider == "ollama" and bool(config.ollama_base_url),
            "gemini_configured": bool(config.gemini_api_key),
            "gemini_coding_model": config.gemini_coding_model,
            "gemini_fallback_model": config.gemini_fallback_model,
            "gemini_min_gap_sec": config.gemini_min_gap_sec,
            "max_repairs": config.max_repairs,
            "max_runs_per_process": config.max_runs_per_process,
            "agents": [
                {"id": "supervisor", "name": "Supervisor", "description": "Local Ollama: scopes rich product brief + DPDP/GDPR + compulsory WCAG 2.1 AA.", "prompt": prompts.SUPERVISOR},
                {"id": "architecture", "name": "Architecture", "description": "Local Ollama: designs complex contract & 3 logical generation batches.", "prompt": prompts.ARCHITECT},
                {"id": "code_generation", "name": "Code generation", "description": "Gemini API (Ollama fallback): batched Vue 3 TS, FastAPI & preview.html with checkpoints.", "prompt": prompts.GENERATOR},
                {"id": "testing", "name": "Testing", "description": "Local Ollama + BuildProvider: static/build safety, WCAG 2.1 AA & privacy checks.", "prompt": prompts.TESTER},
                {"id": "debugging", "name": "Debugging", "description": "Local Ollama first; escalates failing files to Gemini on retry 2 (max 2 repairs, tests immutable).", "prompt": prompts.DEBUGGER},
                {"id": "code_quality", "name": "Code quality", "description": "Local Ollama: reviews blockers, API alignment, privacy & preview safety.", "prompt": prompts.QUALITY},
            ],
            "allowlists": {
                "npm": sorted(ALLOWED_NPM_DEPENDENCIES),
                "python": sorted(ALLOWED_PYTHON_DEPENDENCIES),
                "roots": [*ALLOWED_ROOTS, *sorted(ALLOWED_ROOT_FILES)],
            },
            "compliance_packs": get_policy_pack_catalog(),
        }

    @application.get("/v1/benchmark/tasks", dependencies=[Depends(verify_api_key)])
    async def get_benchmark_tasks() -> dict[str, Any]:
        if not _BENCHMARK_PATH.exists():
            return {"tasks": []}
        return {"tasks": json.loads(_BENCHMARK_PATH.read_text(encoding="utf-8"))}

    @application.get("/v1/docs", dependencies=[Depends(verify_api_key)])
    async def get_docs() -> dict[str, Any]:
        docs: list[dict[str, str]] = []
        base = _DOCS_DIR.resolve()
        for slug, title, filename in _DOC_REGISTRY:
            candidate = (base / filename).resolve()
            content = ""
            if candidate.is_relative_to(base) and candidate.is_file():
                content = candidate.read_text(encoding="utf-8")
            docs.append({"slug": slug, "title": title, "content": content})
        return {"docs": docs}

    @application.get("/v1/runs", dependencies=[Depends(verify_api_key)])
    async def list_runs() -> dict[str, Any]:
        return {"runs": runtime["store"].list_runs(limit=20)}

    @application.post(
        "/v1/runs",
        response_model=RunAcceptedResponse,
        status_code=202,
        dependencies=[Depends(verify_api_key)],
    )
    async def create_run(
        payload: RunRequest,
        idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    ) -> RunAcceptedResponse:
        if config.persistence_mode == "remote":
            raise HTTPException(403, detail="Create an authorized run through Workspace Service")
        if unsupported_stack_requested(payload.prompt):
            raise HTTPException(status_code=422, detail=unsupported_stack_message())
        run_id = str(uuid.uuid4())
        compliance_profile = resolve_compliance_profile(payload.prompt, payload.compliance_region)
        initial_state = {
            "run_id": run_id,
            "project_id": payload.project_id,
            "base_revision": payload.base_revision,
            "prompt": payload.prompt,
            "stack": SUPPORTED_STACK,
            "compliance_profile": compliance_profile,
            "status": "queued",
            "repair_count": 0,
            "plan_approved": False,
            "review_approved": False,
            "export_eligible": False,
        }
        try:
            actual_run_id, replay = runtime["store"].create_run(
                run_id,
                payload.project_id,
                payload.base_revision,
                payload.model_dump(mode="json"),
                initial_state,
                idempotency_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        if not replay:
            try:
                launch(
                    actual_run_id,
                    lambda: execute_graph(actual_run_id, initial_state=initial_state),
                )
            except HTTPException:
                await progress(
                    actual_run_id,
                    "run",
                    "failed",
                    "Run capacity is currently full; submit the request again with a new key.",
                )
                raise
        current = runtime["store"].get_run(actual_run_id)
        return RunAcceptedResponse(
            run_id=actual_run_id,
            status=current["status"] if current else "queued",
            idempotent_replay=replay,
        )

    @application.get("/v1/runs/{run_id}", dependencies=[Depends(verify_api_key)])
    async def get_run(run_id: str) -> dict[str, Any]:
        result = runtime["store"].get_run(run_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Run not found")
        task = runtime["tasks"].get(run_id)
        if (
            result["status"] in {"awaiting_plan", "awaiting_review"}
            and task
            and not task.done()
        ):
            await task
            result = runtime["store"].get_run(run_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Run not found")
        return result

    @application.get("/v1/runs/{run_id}/events", dependencies=[Depends(verify_api_key)])
    async def run_events(
        run_id: str,
        request: Request,
        after: int = 0,
    ) -> StreamingResponse:
        if runtime["store"].get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="Run not found")

        async def event_stream() -> AsyncIterator[str]:
            cursor = after
            while not await request.is_disconnected():
                events = runtime["store"].get_events(run_id, cursor)
                for event in events:
                    cursor = event["sequence"]
                    yield f"id: {cursor}\nevent: progress\ndata: {json.dumps(event)}\n\n"
                run = runtime["store"].get_run(run_id)
                if run and run["status"] in _TERMINAL_STATES:
                    break
                if not events:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.4)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @application.post(
        "/v1/runs/{run_id}/plan-approval",
        dependencies=[Depends(verify_api_key)],
    )
    async def approve_plan(run_id: str, payload: PlanApprovalBody) -> dict[str, str]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        if run["status"] != "awaiting_plan":
            raise HTTPException(status_code=409, detail="Run is not waiting for plan approval")
        if config.persistence_mode == "remote":
            raise HTTPException(409,"Use Workspace plan approval")
        decision = payload.model_dump(mode="json")
        edited = decision.get("edited_plan")
        if isinstance(edited, dict):
            title = str(edited.get("title") or "").strip().lower()
            summary = str(edited.get("summary") or "").strip().lower()
            audience = str(edited.get("audience") or "").strip().lower()
            if title == "string" and (summary.startswith("string") or audience == "string"):
                logger.warning(
                    "Ignored Swagger placeholder edited_plan on run %s to preserve generated plan.",
                    run_id,
                )
                decision["edited_plan"] = None
        await launch_resume(run_id, decision)
        return {"run_id": run_id, "status": "resuming"}

    @application.post("/v1/runs/{run_id}/review", dependencies=[Depends(verify_api_key)])
    async def review_candidate(run_id: str, payload: CandidateReviewBody) -> dict[str, str]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        if run["status"] not in {"awaiting_review", "awaiting_user_approval"}:
            raise HTTPException(status_code=409, detail="Run is not waiting for candidate review")
        if config.persistence_mode == "remote" and (not payload.approved or payload.request_changes):
            raise HTTPException(409,"Use Workspace controls")
        if config.persistence_mode == "remote" and payload.approved:
            state = run["state"]
            try:
                await runtime["persistence"].approved_revision(run_id, state["candidate_id"], state["source_hash"])
            except PersistenceError:
                raise HTTPException(409, detail="Approve and commit this exact candidate at Workspace Service first") from None
        await launch_resume(run_id, payload.model_dump(mode="json"))
        return {"run_id": run_id, "status": "resuming"}

    @application.post("/v1/runs/{run_id}/cancel", dependencies=[Depends(verify_api_key)])
    async def cancel_run(run_id: str) -> dict[str, str]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        if run["status"] in _TERMINAL_STATES:
            raise HTTPException(status_code=409, detail="Run is already complete")
        if config.persistence_mode == "remote":
            raise HTTPException(403,"Use Workspace controls")
        task = runtime["tasks"].get(run_id)
        if task and not task.done():
            task.cancel()
        else:
            await progress(run_id, "run", "cancelled", "Run cancellation was requested.")
        return {"run_id": run_id, "status": "cancelling"}

    @application.get("/v1/runs/{run_id}/checkpoint", dependencies=[Depends(verify_api_key)])
    async def get_run_checkpoint(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        ckpt = runtime["checkpoint_store"].load(run_id)
        if ckpt is None:
            return {"run_id": run_id, "exists": False, "completed_batches": [], "file_count": 0}
        return {
            "run_id": run_id,
            "exists": True,
            "status": ckpt.get("status"),
            "completed_batches": ckpt.get("completed_batches", []),
            "batch_responses": ckpt.get("batch_responses", {}),
            "file_count": len(ckpt.get("files") or {}),
            "last_error": ckpt.get("last_error"),
            "updated_at": ckpt.get("updated_at"),
        }

    @application.post("/v1/runs/{run_id}/resume", dependencies=[Depends(verify_api_key)])
    async def resume_run(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        if run["status"] in {"approved", "rejected"}:
            raise HTTPException(status_code=409, detail="Completed approved/rejected run cannot be resumed")
        ckpt = runtime["checkpoint_store"].load(run_id)
        completed = ckpt.get("completed_batches", []) if ckpt else []
        await progress(
            run_id,
            "run",
            "generating",
            f"[RESUMED] Resuming run from checkpoint ({len(completed)} completed batch(es) will be skipped).",
            {"completed_batches": len(completed)},
        )
        launch(run_id, lambda: execute_graph(run_id, recover=True))
        return {"run_id": run_id, "status": "resuming", "completed_batches": completed}

    @application.get("/v1/runs/{run_id}/traces", dependencies=[Depends(verify_api_key)])
    async def get_run_traces(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        return runtime["tracer"].get_run_traces(run_id)

    @application.get("/v1/runs/{run_id}/export.zip", dependencies=[Depends(verify_api_key)])
    async def export_zip(run_id: str) -> Response:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        if run["status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail="Run must be explicitly approved before exporting a ZIP archive.",
            )
        state = run.get("state") or {}
        files = state.get("candidate") or []
        if not files:
            raise HTTPException(
                status_code=409,
                detail="No generated files are available for this run.",
            )
        approved_hash = str(state.get("approved_source_hash") or "")
        current_hash = compute_source_hash(files)
        if approved_hash and approved_hash != current_hash:
            raise HTTPException(
                status_code=409,
                detail="Approved source hash mismatch; re-review the edited candidate before exporting.",
            )
        plan_title = (state.get("plan") or {}).get("title") or "site-studio-app"
        filename = f"{_slugify(plan_title)}.zip"
        zip_bytes = build_zip_bytes(files)
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Source-Hash": current_hash,
            },
        )

    @application.post(
        "/v1/runs/{run_id}/preview/start",
        dependencies=[Depends(verify_api_key)],
    )
    async def start_run_preview(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        files = (run.get("state") or {}).get("candidate") or []
        if not files:
            raise HTTPException(
                status_code=409,
                detail="No generated files are available yet. Wait until Codegen completes.",
            )
        try:
            status = await runtime["preview_manager"].start_preview(run_id, files)
        except PreviewRuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        await progress(
            run_id,
            "preview",
            "running",
            f"Live preview backend started (no Docker) with SQLAlchemy DB ({status['database_mode']}) via httpx proxy.",
            {"port": status["port"], "database_mode": status["database_mode"]},
        )
        return status

    @application.get(
        "/v1/runs/{run_id}/preview/status",
        dependencies=[Depends(verify_api_key)],
    )
    async def get_run_preview_status(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        try:
            return await runtime["preview_manager"].get_status(run_id)
        except PreviewRuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post(
        "/v1/runs/{run_id}/preview/stop",
        dependencies=[Depends(verify_api_key)],
    )
    async def stop_run_preview(run_id: str) -> dict[str, Any]:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        result = await runtime["preview_manager"].stop_preview(run_id)
        await progress(run_id, "preview", "stopped", "Live preview backend stopped.")
        return result

    @application.get(
        "/v1/runs/{run_id}/preview",
        dependencies=[Depends(verify_api_key)],
    )
    async def get_run_live_preview(run_id: str) -> HTMLResponse:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        files = (run.get("state") or {}).get("candidate") or []
        if not files:
            raise HTTPException(
                status_code=409,
                detail="No generated files are available yet for live preview.",
            )
        try:
            html = runtime["preview_manager"].render_live_preview_html(run_id, files)
        except PreviewRuntimeError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return HTMLResponse(
            content=html,
            headers={
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": (
                    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                    "style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:"
                ),
            },
        )

    @application.api_route(
        "/v1/runs/{run_id}/preview/api/{sub_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        dependencies=[Depends(verify_api_key)],
    )
    async def proxy_run_preview_api(
        run_id: str,
        sub_path: str,
        request: Request,
    ) -> Response:
        run = runtime["store"].get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        body = await request.body()
        try:
            status_code, content, headers = await runtime["preview_manager"].proxy_api(
                run_id=run_id,
                method=request.method,
                sub_path=sub_path,
                query_string=str(request.url.query),
                body=body,
                content_type=request.headers.get("content-type"),
            )
        except PreviewRuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return Response(content=content, status_code=status_code, headers=headers)

    @application.get("/")
    async def root() -> dict[str, Any]:
        return {
            "service": "site-studio-agent-orchestrator",
            "status": "ok",
            "mode": "headless_api",
            "docs": "/docs",
            "health": "/health",
            "meta": "/v1/meta",
            "persistence_mode": config.persistence_mode,
            "build_provider": config.build_provider,
            "local_preview_runner_enabled": config.enable_local_preview_runner,
            "preview_database_mode": (
                "postgresql"
                if "postgres" in config.preview_database_url.lower()
                else "sqlite"
            ),
        }

    return application


app = create_app()
