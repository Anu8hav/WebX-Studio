"""Build Service FastAPI application.

Endpoints:
  GET  /health          public liveness
  GET  /ready           public readiness
  POST /builds          internal-auth; verify + build a candidate in Daytona
  POST /preview/start   internal-auth; start a disposable preview sandbox
  GET  /preview/status  internal-auth; preview status for a run
  GET  /preview/url     internal-auth; signed Daytona preview URL for a run
  POST /preview/stop    internal-auth; delete a preview sandbox

Generated code is only ever executed inside Daytona, never on this host.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.auth import verify_internal_service_key
from app.models import BuildDiagnostic, BuildRequest, BuildResult
from app.preview import PreviewManager
from app.runtime_verification import verify_frontend_build
from app.settings import Settings, get_settings
from app.validation import BuildRejected, build_request_from_payload, enforce_request_size, validate_source_files

logger = logging.getLogger("build-service")


def _failed_result(build_request: BuildRequest, category: str, detail: str) -> BuildResult:
    return BuildResult(
        build_id=f"daytona-{uuid.uuid4().hex[:12]}",
        provider="daytona",
        passed=False,
        profile="daytona_frontend_build",
        runtime_build="failed",
        checks=[{"name": "runtime_policy", "passed": False, "detail": detail}],
        diagnostics=[BuildDiagnostic(severity="error", path="", message=detail)],
        warning=category,
    )


async def _json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid JSON body",
        ) from exc
    if not isinstance(body, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid JSON body",
        )
    return body


def _build_result(build_request: BuildRequest, result: dict) -> BuildResult:
    checks = result.get("checks", [])
    diagnostics = [
        BuildDiagnostic(
            severity="error",
            path="",
            message=f"[{check['name']}] {check['detail']}",
        )
        for check in checks
        if not check["passed"]
    ]
    return BuildResult(
        build_id=f"daytona-{uuid.uuid4().hex[:12]}",
        provider="daytona",
        passed=bool(result.get("passed")),
        profile=str(result.get("profile", "daytona_frontend_build")),
        runtime_build="passed" if result.get("passed") else "failed",
        database_persistence="not_run",
        migration_status="not_run",
        health_status="not_run",
        preview_url=None,
        checks=checks,
        diagnostics=diagnostics,
        warning=str(result.get("failure_category") or ""),
    )


def _run_build(build_request: BuildRequest, settings: Settings) -> BuildResult:
    """Blocking build pipeline (runs in a worker thread)."""

    try:
        validate_source_files(
            build_request.files,
            settings.max_files,
            settings.max_file_bytes,
            build_request.source_hash,
        )
    except BuildRejected as exc:
        return _failed_result(build_request, exc.failure_category, exc.detail)

    result = verify_frontend_build(build_request.files)
    return _build_result(build_request, result)


def create_app(
    settings: Optional[Settings] = None,
    preview_manager: Optional[PreviewManager] = None,
) -> FastAPI:
    settings = settings or get_settings()
    settings.validate()

    app = FastAPI(
        title="Site Studio Build Service",
        description="Verifies and builds generated candidates in disposable Daytona sandboxes (port 8002).",
        version="0.1.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    app.state.settings = settings
    app.state.preview_manager = preview_manager or PreviewManager(
        ttl_seconds=settings.preview_ttl_seconds
    )
    app.state.build_semaphore = asyncio.Semaphore(settings.max_concurrent_builds)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "build-service"}

    @app.get("/ready")
    def readiness() -> dict[str, str]:
        return {"status": "ok", "service": "build-service"}

    @app.post(
        "/builds",
        response_model=BuildResult,
        dependencies=[Depends(verify_internal_service_key)],
    )
    async def builds(request: Request) -> BuildResult:
        content_length = request.headers.get("content-length")
        length = int(content_length) if content_length else None
        enforce_request_size(length, settings.max_request_bytes)

        body = await _json_body(request)
        build_request = build_request_from_payload(body)

        async with app.state.build_semaphore:
            return await asyncio.to_thread(_run_build, build_request, settings)

    @app.post(
        "/preview/start",
        dependencies=[Depends(verify_internal_service_key)],
    )
    async def preview_start(request: Request) -> dict:
        body = await _json_body(request)
        run_id = body.get("run_id")
        files = body.get("files", []) or []
        sandbox_id = body.get("sandbox_id")
        if not run_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="run_id is required")
        manager: PreviewManager = app.state.preview_manager
        return await asyncio.to_thread(manager.start, run_id, files, sandbox_id)

    @app.get(
        "/preview/status",
        dependencies=[Depends(verify_internal_service_key)],
    )
    async def preview_status(request: Request) -> dict:
        run_id = request.query_params.get("run_id")
        if not run_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="run_id is required")
        manager: PreviewManager = app.state.preview_manager
        return manager.status(run_id)

    @app.get(
        "/preview/url",
        dependencies=[Depends(verify_internal_service_key)],
    )
    async def preview_url(request: Request) -> dict:
        run_id = request.query_params.get("run_id")
        if not run_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="run_id is required")
        manager: PreviewManager = app.state.preview_manager
        try:
            url = await asyncio.to_thread(manager.signed_url, run_id)
        except KeyError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active preview for this run")
        return {"preview_url": url}

    @app.post(
        "/preview/stop",
        dependencies=[Depends(verify_internal_service_key)],
    )
    async def preview_stop(request: Request) -> dict:
        body = await _json_body(request)
        run_id = body.get("run_id")
        if not run_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="run_id is required")
        manager: PreviewManager = app.state.preview_manager
        await asyncio.to_thread(manager.stop, run_id)
        return {"status": "stopped", "run_id": run_id}

    return app


app = create_app()
