"""Build/Preview provider abstraction preserving static verification, optional HTTP Build Service (:8002),
and a clean placeholder boundary for Daytona once the actual Daytona implementation is reviewed.
"""

from __future__ import annotations

import uuid
import asyncio
from datetime import datetime
from urllib.parse import urlsplit
from typing import Any, Protocol

import httpx

from app.adapters.models import (
    BuildDiagnostic,
    BuildProviderError,
    BuildRequest,
    BuildResult,
)
from app.settings import Settings
from app.verification import verify_candidate


class BuildProvider(Protocol):
    mode: str

    async def verify_and_build(self, request: BuildRequest) -> BuildResult: ...

    async def healthcheck(self) -> dict[str, Any]: ...


class StaticBuildProvider:
    """Default local provider wrapping app/verification.py (never executes generated code)."""

    mode = "static"

    async def verify_and_build(self, request: BuildRequest) -> BuildResult:
        report = verify_candidate(
            request.files,
            request.acceptance_checks,
            request.compliance_profile,
        )
        diagnostics = [
            BuildDiagnostic(
                severity="error",
                path="",
                message=f"[{check['name']}] {check['detail']}",
            )
            for check in report["checks"]
            if not check["passed"]
        ]
        return BuildResult(
            build_id=f"static-{uuid.uuid4().hex[:12]}",
            provider="static",
            passed=bool(report["passed"]),
            profile=str(report.get("profile", "static_only")),
            runtime_build=str(report.get("runtime_build", "not_run")),
            database_persistence=str(report.get("database_persistence", "not_run")),
            migration_status="not_run",
            health_status="not_run",
            preview_url=None,
            checks=list(report["checks"]),
            diagnostics=diagnostics,
            warning=str(report.get("warning", "")),
        )

    async def healthcheck(self) -> dict[str, Any]:
        return {"provider": "static", "status": "ok", "runtime_build": "not_run"}


class HttpBuildServiceClient:
    """Build operations are durable before the first network request."""

    mode = "http"

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.build_service_url.rstrip("/")
        self.internal_token = settings.build_service_internal_key or settings.internal_service_token
        self.store = None
        self.timeout = httpx.Timeout(
            timeout=settings.build_service_read_timeout_seconds,
            connect=settings.http_connect_timeout_seconds,
        )
        if not self.base_url:
            raise BuildProviderError(
                "BUILD_SERVICE_URL is required when BUILD_PROVIDER=http"
            )
        if not self.internal_token.strip():
            raise BuildProviderError("INTERNAL_SERVICE_TOKEN is required when BUILD_PROVIDER=http")

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.internal_token:
            headers["X-Internal-Service-Key"] = self.internal_token
        return headers

    async def request(self, method, path, *, key=None, **kwargs):
        headers = self._headers()
        if key:
            headers["Idempotency-Key"] = key
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False, trust_env=False) as client:
            response = await client.request(method, self.base_url + path, headers=headers, **kwargs)
        if response.status_code in (404,503):
            return response.status_code, {}
        if response.status_code not in (200,202):
            raise BuildProviderError("Build request rejected")
        data = response.json()
        if not isinstance(data, dict):
            raise BuildProviderError("Invalid Build response")
        return response.status_code, data

    @staticmethod
    def operation(data, operation_id, run_id):
        if (data.get("operation_id") != operation_id or data.get("run_id") != run_id
                or data.get("status") not in {"queued","running","completed","failed","timed_out","cancelled"}
                or data.get("cleanup_status") not in {"complete","pending","failed"}):
            raise BuildProviderError("Invalid Build operation")
        datetime.fromisoformat(data["deadline_at"])
        return data["status"]

    async def verify_and_build(self, request: BuildRequest) -> BuildResult:
        # The application injects its RunStore. Unattached diagnostic clients never replay.
        key, post = (self.store.build_operation(request, request._attempt) if self.store
                     else (str(uuid.uuid4()), True))
        path = f"/builds/operations/{key}"
        failures = 0
        posts = 0
        try:
            async with asyncio.timeout(self.timeout.read + 30):
                while True:
                    try:
                        if post:
                            posts += 1
                            code, data = await self.request("POST","/builds",key=key,json=request.model_dump(mode="json"))
                            if code == 200:
                                break
                            if code == 404:
                                raise BuildProviderError("Build unavailable")
                        else:
                            code, data = await self.request("GET",path)
                    except httpx.RequestError:
                        if not self.store:
                            raise
                        code = 503
                    post = False
                    if code in (404,503):
                        failures += 1
                        if failures > 3 or not self.store:
                            raise BuildProviderError("Build outcome unknown")
                        post = code == 404 and posts < 2
                        await asyncio.sleep(0.2 * 2**failures)
                        continue
                    status = self.operation(data,key,request.run_id)
                    if status == "completed":
                        data = data["result"]
                        break
                    if status not in {"queued","running"}:
                        raise BuildProviderError("Build did not complete")
                    await asyncio.sleep(1)
            result = BuildResult.model_validate(data,strict=True)
            if result.preview_url is not None:
                raise BuildProviderError("Unexpected preview capability")
            return result
        except (httpx.TimeoutException, TimeoutError):
            raise BuildProviderError("Build Service timed out") from None
        except (httpx.RequestError, KeyError, ValueError, TypeError):
            raise BuildProviderError("Build Service unavailable") from None

    async def cancel(self, run_id, key):
        code,data = await self.request("POST", f"/builds/operations/{key}/cancel")
        if code not in (200,202):
            raise BuildProviderError("Cancellation unconfirmed")
        status = self.operation(data,key,run_id)
        return status not in {"queued","running"} and data["cleanup_status"] == "complete"

    async def preview(self, action, run_id, *, key=None, source=None):
        if action in {"start","stop"}:
            for attempt in range(3):
                try:
                    code,data = await self.request("POST","/preview/"+action,key=key,
                                                   json={"run_id":run_id,**(source or {})})
                except httpx.RequestError:
                    code = 503
                if code != 503 or not key or attempt == 2:
                    break
                await asyncio.sleep(0.25 * 2**attempt)
        else:
            code,data = await self.request("GET","/preview/"+action,params={"run_id":run_id})
        if code != 200:
            raise BuildProviderError("Preview unavailable")
        if action == "url":
            url = data["preview_url"]
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or "\\" in url:
                raise BuildProviderError("Invalid preview URL")
            return {"preview_url":url}
        if action == "stop" and (data.get("status") != "stopped" or data.get("run_id") != run_id):
            raise BuildProviderError("Preview stop unconfirmed")
        if action == "start" and data.get("status") != "running":
            raise BuildProviderError("Preview start unconfirmed")
        if data.get("status") == "running":
            datetime.fromisoformat(data["expires_at"])
        return data

    async def healthcheck(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.get(f"{self.base_url}/health", headers=self._headers())
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            raise BuildProviderError(f"Build Service healthcheck failed ({type(exc).__name__})") from exc


class DaytonaBuildProvider:
    """Abstraction boundary reserved for wrapping the existing Daytona implementation.

    No Daytona SDK or sandbox runner code was found in this repository. Once the team's
    Daytona module is reviewed, bind it here without modifying the LangGraph pipeline.
    """

    mode = "daytona"

    async def verify_and_build(self, request: BuildRequest) -> BuildResult:
        raise BuildProviderError(
            "Daytona implementation is not present in this repository yet. "
            "Use BUILD_PROVIDER=static for local verification or attach the reviewed Daytona module."
        )

    async def healthcheck(self) -> dict[str, Any]:
        return {
            "provider": "daytona",
            "status": "unconfigured",
            "detail": "Attach reviewed Daytona module to enable sandbox execution.",
        }


def create_build_provider(settings: Settings) -> BuildProvider:
    provider = (settings.build_provider or "static").strip().lower()
    if provider == "static":
        return StaticBuildProvider()
    if provider == "http":
        return HttpBuildServiceClient(settings)
    if provider == "daytona":
        return DaytonaBuildProvider()
    raise BuildProviderError(
        f"Unsupported BUILD_PROVIDER: {provider!r} (expected 'static', 'http', or 'daytona')"
    )
