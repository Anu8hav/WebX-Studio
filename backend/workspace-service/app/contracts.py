"""Agent-compatible file read contracts and source-hash semantics."""
import hashlib
import json
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MAX_MANIFEST_FILES = 1000
MAX_BATCH_PATHS = 25
MAX_PATH_LENGTH = 240
MAX_BATCH_REQUEST_BYTES = 64 * 1024
MAX_BATCH_RESPONSE_BYTES = 400_000


class FileManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=MAX_PATH_LENGTH)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    language: str = "text"
    summary: str = ""
    symbols: list[str] = Field(default_factory=list)


class ProjectManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    revision_id: UUID
    files: list[FileManifestEntry] = Field(default_factory=list)
    active_file: str | None = None
    source_hash: str = ""


class ProjectFileContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=MAX_PATH_LENGTH)
    content: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class BatchFilesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision_id: UUID
    paths: list[Annotated[str, Field(min_length=1, max_length=MAX_PATH_LENGTH)]] = Field(
        min_length=1, max_length=MAX_BATCH_PATHS
    )


# ---------------------------------------------------------------------------
# B05 authentication contracts
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=255)
    password: str


class TokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict[str, Any]


class UserProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str
    full_name: str | None = None
    is_active: bool


# ---------------------------------------------------------------------------
# B06 workspace and project lifecycle contracts
# ---------------------------------------------------------------------------

class CreateWorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    description: str | None = None
    owner_id: str
    created_at: Any
    updated_at: Any


class CreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    framework: str | None = Field(default=None, max_length=50)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    workspace_id: str
    created_by: str
    name: str
    description: str | None = None
    framework: str | None = None
    status: str
    created_at: Any
    updated_at: Any
    snapshot_id: str | None = None
    source_revision: int | None = None
    source_hash: str | None = None


class UpdateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    framework: str | None = Field(default=None, max_length=50)


class ReopenProjectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    status: str


# ---------------------------------------------------------------------------
# I03 agent source persistence contracts (match AI_Web/app/adapters/models.py)
# ---------------------------------------------------------------------------

class CandidateSnapshotPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    base_revision: str
    run_id: str
    source_hash: str
    files: list[dict[str, str]]
    verification_summary: dict[str, Any] = Field(default_factory=dict)
    quality_summary: dict[str, Any] = Field(default_factory=dict)
    compliance_profile: dict[str, Any] = Field(default_factory=dict)


class CommitRevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    expected_revision: str
    candidate_id: str
    run_id: str
    source_hash: str
    approved_by: str = "reviewer"
    approved: bool = False


class CommitRevisionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    revision_id: str
    source_hash: str
    committed: bool = True


def _canonical_source_hash(canonical: list[dict[str, Any]]) -> str:
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def compute_source_hash(files: list[dict[str, Any]]) -> str:
    """Mirror AI_Web/app/adapters/models.py::compute_source_hash exactly."""
    canonical = [
        {
            "path": str(item.get("path", "")).strip(),
            "content_hash": hashlib.sha256(str(item.get("content", "")).encode("utf-8")).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry.get("path", "")).strip())
    ]
    return _canonical_source_hash(canonical)


def compute_source_hash_from_entries(entries: list[dict[str, Any]]) -> str:
    """Apply the Agent DTO algorithm to already-hashed snapshot entries."""
    canonical = [
        {"path": str(item["path"]).strip(), "content_hash": str(item["sha256"])}
        for item in sorted(entries, key=lambda entry: str(entry["path"]).strip())
    ]
    return _canonical_source_hash(canonical)
