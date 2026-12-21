"""Typed request/response models and error types for Workspace and Build service adapters.

Note: These models express the *capabilities and payloads* required by the Agent Service
for team agreement. Exact URL paths on the Workspace (:8000) and Build (:8002) services
remain configurable and are NOT assumed finalized.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr


class PersistenceError(RuntimeError):
    """Raised when authoritative persistence fails (never silently falls back in remote mode)."""


class RevisionConflictError(PersistenceError):
    """Raised when expected_revision does not match the current revision (HTTP 409)."""


class BuildProviderError(RuntimeError):
    """Raised when a configured build/preview provider cannot execute or respond."""


class FileManifestEntry(BaseModel):
    path: str
    content_hash: str
    size_bytes: int = Field(ge=0)
    language: str = "text"
    summary: str = ""
    symbols: list[str] = Field(default_factory=list)


class ProjectManifest(BaseModel):
    project_id: str
    revision_id: str
    files: list[FileManifestEntry] = Field(default_factory=list)
    active_file: str | None = None
    source_hash: str = ""


class ProjectFileContent(BaseModel):
    path: str
    content: str
    content_hash: str


class CandidateSnapshotPayload(BaseModel):
    project_id: str
    base_revision: str
    run_id: str
    source_hash: str
    files: list[dict[str, str]]
    verification_summary: dict[str, Any] = Field(default_factory=dict)
    quality_summary: dict[str, Any] = Field(default_factory=dict)
    compliance_profile: dict[str, Any] = Field(default_factory=dict)


class CommitRevisionRequest(BaseModel):
    project_id: str
    expected_revision: str
    candidate_id: str
    run_id: str
    source_hash: str
    approved_by: str = "reviewer"


class CommitRevisionResult(BaseModel):
    project_id: str
    revision_id: str
    source_hash: str
    committed: bool = True


class BuildDiagnostic(BaseModel):
    severity: Literal["error", "warning", "info"] = "error"
    path: str = ""
    line: int | None = None
    message: str


class BuildRequest(BaseModel):
    _attempt: int = PrivateAttr(default=0)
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


def compute_source_hash(files: list[dict[str, Any]]) -> str:
    """Compute a deterministic SHA-256 hash across sorted normalized project files."""
    canonical = [
        {
            "path": str(item.get("path", "")).strip(),
            "content_hash": hashlib.sha256(str(item.get("content", "")).encode("utf-8")).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry.get("path", "")).strip())
    ]
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
