"""Private Daytona Build and preview APIs."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.auth import verify_internal_service_key
from app.lifecycle import Lifecycle
from app.models import BuildDiagnostic, BuildOperation, BuildResult, PreviewMetadata, PreviewStartRequest, PreviewStopRequest
from app.operations import build_operation, utc_timestamp
from app.preview import (
    PREVIEW_PORT,
    PreviewSandboxMissing,
    running_preview_sandbox,
    signed_preview_url,
    start_preview,
    validate_preview_manifests,
)
from app.runtime_verification import verify_frontend_build
from app.settings import Settings, get_settings
from app.validation import BuildRejected, build_request_from_payload, enforce_request_size, validate_source_files

logger = logging.getLogger("build-service")
internal = [Depends(verify_internal_service_key)]


async def _json_body(request: Request, limit: int) -> dict:
    raw = bytearray()
    try:
        length = request.headers.get("content-length")
        enforce_request_size(int(length) if length is not None else None, limit)
        async for chunk in request.stream():
            enforce_request_size(len(raw) + len(chunk), limit)
            raw.extend(chunk)
        body = json.loads(raw)
        if isinstance(body, dict):
            return body
    except (ValueError, OverflowError):
        pass
    raise HTTPException(422, "Invalid JSON body")


def _key(request: Request) -> str:
    value = request.headers.get("idempotency-key", "")
    if not re.fullmatch(r"[A-Za-z0-9._~-]{8,128}", value):
        raise HTTPException(422, "Invalid or missing Idempotency-Key")
    return value


def _run_build(build_request, settings, session_factory) -> dict:
    try:
        validate_source_files(
            build_request.files, settings.max_files, settings.max_file_bytes, build_request.source_hash,
        )
    except BuildRejected as exc:
        result = {
            "passed": False,
            "failure_category": exc.failure_category,
            "checks": [{"name": "runtime_policy", "passed": False, "detail": exc.detail}],
        }
    else:
        result = verify_frontend_build(build_request.files, session_factory=session_factory)
    checks = result.get("checks", [])
    return BuildResult(
        build_id=f"daytona-{uuid.uuid4().hex[:12]}",
        provider="daytona",
        passed=bool(result.get("passed")),
        profile=result.get("profile", "daytona_frontend_build"),
        runtime_build="passed" if result.get("passed") else "failed",
        checks=checks,
        diagnostics=[
            BuildDiagnostic(path="", message=f"[{check['name']}] {check['detail']}")
            for check in checks if not check["passed"]
        ],
        warning=result.get("failure_category") or "",
    ).model_dump(mode="json")


def _preview_metadata(row) -> dict:
    if row is None:
        return {"status": "not_started"}
    data = {"status": row["status"]}
    if row["expires_at"] is not None:
        data["expires_at"] = utc_timestamp(row["expires_at"])
    if row["status"] == "running":
        data.update(sandbox_id=row["sandbox_id"], port=PREVIEW_PORT)
    return data


async def _wait_for_operation(task):
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.validate()
    lifecycle = Lifecycle(settings)
    store = lifecycle.store

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        with store.open():
            store.reconcile()
            store.expire_previews()
            sweeper = asyncio.create_task(lifecycle.sweep())
            try:
                yield
            finally:
                await lifecycle.shutdown(sweeper)

    app = FastAPI(title="Site Studio Build Service", version="0.1.0", lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: settings

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled Build Service error (%s)", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/health")
    @app.get("/ready")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "build-service"}

    def get_build(key: str):
        row = store.get("build", key)
        if row is None:
            raise HTTPException(404, "Build operation not found")
        if row["status"] in ("queued", "running") and row["deadline"] <= time.time():
            row = store.finish("build", key, "timed_out")
            lifecycle.interrupt("build", key)
            lifecycle.schedule_cleanup(row)
        return row

    @app.post("/builds", dependencies=internal, response_model=BuildResult, responses={202: {"model": BuildOperation}})
    async def builds(request: Request):
        build_request = build_request_from_payload(await _json_body(request, settings.max_request_bytes))
        key = _key(request)
        try:
            row, accepted = store.accept(
                "build", key, build_request.model_dump(mode="json"), time.time() + settings.build_timeout_seconds,
            )
        except ValueError:
            raise HTTPException(422, "Invalid build request") from None
        if accepted:
            work = lifecycle.launch(row, lambda session: _run_build(build_request, settings, session))
            await _wait_for_operation(work)
        operation = build_operation(get_build(key))
        if operation["status"] in ("queued", "running"):
            return JSONResponse(operation, status_code=202)
        if operation["result"] is None:
            raise HTTPException(503, "Build did not complete")
        return operation["result"]

    @app.get("/builds/operations/{operation_id}", dependencies=internal, response_model=BuildOperation)
    async def build_status(operation_id: str):
        return build_operation(get_build(operation_id))

    @app.post("/builds/operations/{operation_id}/cancel", dependencies=internal, response_model=BuildOperation)
    async def build_cancel(operation_id: str):
        row = get_build(operation_id)
        if row["status"] in ("queued", "running"):
            row = store.finish("build", operation_id, "cancelled")
            lifecycle.interrupt("build", operation_id)
        if row["cleanup_status"] != "complete":
            await lifecycle.cleanup(row)
        return build_operation(get_build(operation_id))

    def current_preview(run_id: str):
        store.expire_previews()
        previews = store.previews(run_id)
        return previews[0] if previews else None

    def mark_preview_missing(row):
        store.query("""
            UPDATE operations SET status='failed', cleanup_status='complete'
            WHERE kind='preview' AND key=? AND status='running'
        """, row["key"])

    async def verify_preview_sandbox(row):
        try:
            await asyncio.wait_for(asyncio.to_thread(running_preview_sandbox, row), timeout=4)
        except PreviewSandboxMissing:
            mark_preview_missing(row)
        except Exception:
            raise HTTPException(503, "Preview status unavailable") from None

    @app.post("/preview/start", dependencies=internal, response_model=PreviewMetadata)
    async def preview_start(request: Request):
        body = await _json_body(request, settings.max_request_bytes)
        key = _key(request)
        try:
            start = PreviewStartRequest.model_validate(body)
            validate_source_files(start.files, settings.max_files, settings.max_file_bytes, start.source_hash)
            validate_preview_manifests(start.files)
        except (ValidationError, BuildRejected, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(422, "Invalid preview source or binding") from None

        current = current_preview(start.run_id)
        if start.sandbox_id is not None and (
            current is None or current["status"] != "running" or current["key"] != key
            or any(current[field] != getattr(start, field) for field in (
                "sandbox_id", "project_id", "candidate_id", "source_hash",
            ))
        ):
            raise HTTPException(409, "Preview sandbox binding mismatch")

        row, accepted = store.accept(
            "preview", key, start.model_dump(exclude={"sandbox_id"}, mode="json"),
            time.time() + settings.build_timeout_seconds,
        )
        if accepted:
            if current is not None:
                lifecycle.stop_preview(current)

            def work(session):
                with session() as runner:
                    start_preview(runner, start.files, settings.preview_domain)

            task = lifecycle.launch(row, work, preview_ttl=settings.preview_ttl_seconds)
        else:
            task = lifecycle.jobs.get(("preview", key))
        if task is not None:
            await _wait_for_operation(task)
        current = current_preview(start.run_id)
        if not accepted and current and current["key"] == key and current["status"] == "running":
            await verify_preview_sandbox(current)
            current = current_preview(start.run_id)
        if current and current["key"] == key and current["status"] == "running":
            return _preview_metadata(current)
        if current and current["key"] != key:
            raise HTTPException(409, "Preview command was superseded")
        raise HTTPException(503, "Preview did not start or is no longer active")

    @app.get("/preview/status", dependencies=internal)
    async def preview_status(run_id: str):
        row = current_preview(run_id)
        if row and row["status"] == "running":
            await verify_preview_sandbox(row)
            row = current_preview(run_id)
        return _preview_metadata(row)

    @app.get("/preview/url", dependencies=internal)
    async def preview_url(run_id: str):
        row = current_preview(run_id)
        if row is None or row["status"] != "running":
            raise HTTPException(404, "No active preview for this run")
        try:
            url = await asyncio.wait_for(
                asyncio.to_thread(signed_preview_url, row, settings.preview_domain), timeout=7,
            )
        except PreviewSandboxMissing:
            mark_preview_missing(row)
            raise HTTPException(404, "No active preview for this run") from None
        except Exception:
            raise HTTPException(503, "Preview URL unavailable") from None
        current = current_preview(run_id)
        if current["key"] != row["key"] or current["status"] != "running":
            raise HTTPException(404, "No active preview for this run")
        return JSONResponse({"preview_url": url}, headers={"Cache-Control": "no-store"})

    @app.post("/preview/stop", dependencies=internal)
    async def preview_stop(request: Request):
        try:
            body = PreviewStopRequest.model_validate(await _json_body(request, settings.max_request_bytes))
        except ValidationError:
            raise HTTPException(422, "Invalid preview stop request") from None
        for row in store.previews(body.run_id):
            if row["status"] in ("starting", "running"):
                lifecycle.stop_preview(row)
        rows = [row for row in store.previews(body.run_id) if row["cleanup_status"] != "complete"]
        if rows and not all(await asyncio.gather(*(lifecycle.cleanup(row) for row in rows))):
            raise HTTPException(503, "Preview cleanup unconfirmed")
        return {"status": "stopped", "run_id": body.run_id}

    return app


app = create_app()
