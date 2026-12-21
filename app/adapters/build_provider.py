"""Build/Preview provider abstraction preserving static verification, optional HTTP Build Service (:8002),
and a clean placeholder boundary for Daytona once the actual Daytona implementation is reviewed.
"""

from __future__ import annotations

import uuid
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
    """Typed HTTP client for the proposed Build/Preview Service (default :8002).

    Note: Exact endpoint paths are provisional until the Build Service contract is finalized.
    """

    mode = "http"

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.build_service_url.rstrip("/")
        self.internal_token = settings.internal_service_token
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

    async def verify_and_build(self, request: BuildRequest) -> BuildResult:
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.post(
                    f"{self.base_url}/builds",
                    json=request.model_dump(mode="json"),
                    headers=self._headers(),
                )
        except httpx.TimeoutException as exc:
            raise BuildProviderError(
                f"Build Service timed out (@ {self.base_url})"
            ) from exc
        except httpx.RequestError as exc:
            raise BuildProviderError(
                f"Build Service unreachable ({type(exc).__name__} @ {self.base_url})"
            ) from exc

        if response.status_code >= 400:
            raise BuildProviderError(
                f"Build Service returned HTTP {response.status_code}"
            )
        return BuildResult.model_validate(response.json())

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
