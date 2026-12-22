"""Build Service request/response contracts.

These mirror ``AI_Web/app/adapters/models.py`` (BuildRequest / BuildResult /
compute_source_hash) so this service is a drop-in HTTP provider for
HttpBuildServiceClient. They are defined locally to keep
``backend/build-service`` self-contained; AI_Web is not modified and is not a
dependency of this package.

Field names, types and defaults match AI_Web exactly.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class BuildDiagnostic(BaseModel):
    severity: Literal["error", "warning", "info"] = "error"
    path: str = ""
    line: int | None = None
    message: str


class BuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    run_id: str
    revision_id: str
    source_hash: str
    files: list[dict[str, str]] = Field(default_factory=list)
    acceptance_checks: list[str] = Field(default_factory=list)
    compliance_profile: dict[str, Any] = Field(default_factory=dict)
    test_profile: str = "static_only"


class BuildResult(BaseModel):
    build_id: str
    provider: Literal["static", "http", "daytona"]
    passed: bool
    profile: str
    runtime_build: str = "not_run"
    database_persistence: str = "not_run"
    migration_status: str = "not_run"
    health_status: str = "not_run"
    preview_url: str | None = None
    checks: list[dict[str, Any]] = Field(default_factory=list)
    diagnostics: list[BuildDiagnostic] = Field(default_factory=list)
    warning: str = ""


class BuildOperation(BaseModel):
    operation_id: str
    run_id: str
    status: Literal["queued", "running", "completed", "failed", "cancelled", "timed_out"]
    deadline_at: str
    result: BuildResult | None
    cleanup_status: Literal["pending", "complete", "failed"]


class PreviewStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    candidate_id: str = Field(min_length=1)
    source_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    files: list[dict[str, str]]
    sandbox_id: str | None = None


class PreviewStopRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)


class PreviewMetadata(BaseModel):
    status: Literal["running"]
    sandbox_id: str
    port: int
    expires_at: str


def compute_source_hash(files: list[dict[str, Any]]) -> str:
    """Compute a deterministic SHA-256 hash across sorted normalized project files.

    Mirrors AI_Web/app/adapters/models.py::compute_source_hash byte-for-byte.
    """
    canonical = [
        {
            "path": str(item.get("path", "")).strip(),
            "content_hash": hashlib.sha256(
                str(item.get("content", "")).encode("utf-8")
            ).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry.get("path", "")).strip())
    ]
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
