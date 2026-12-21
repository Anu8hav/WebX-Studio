"""Agent-compatible file read contracts and source-hash semantics."""
import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    approved: bool = Field(default=False, strict=True)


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


# Frozen ArchitectureContract, validated locally at both service boundaries.
class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntityField(StrictModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,49}$")
    type: Literal["string", "integer", "number", "boolean", "date", "datetime", "email"]
    required: bool = True
    validation: str | None = Field(default=None, max_length=300)


class EntityContract(StrictModel):
    name: str = Field(pattern=r"^[A-Z][A-Za-z0-9]{0,49}$")
    fields: list[EntityField] = Field(min_length=1, max_length=30)


class ApiOperation(StrictModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str = Field(pattern=r"^/[A-Za-z0-9_/{}/-]*$")
    purpose: str = Field(min_length=3, max_length=300)


class GenerationBatch(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{2,40}$")
    label: str = Field(min_length=3, max_length=120)
    paths: list[str] = Field(min_length=1, max_length=20)
    notes: str = Field(default="", max_length=500)


class DesignDirection(StrictModel):
    archetype: str = Field(
        default="",
        max_length=120,
        description="Domain-native visual archetype, e.g. editorial_portfolio, warm_hospitality, crisp_analytics_ledger, studio_landing, kanban_workspace, museum_gallery.",
    )
    theme_mode: Literal["light", "dark", "warm_light", "editorial_paper", "high_craft_dark"] = "light"
    layout_structure: str = Field(
        default="",
        max_length=240,
        description="Primary spatial architecture, e.g. asymmetric_hero_plus_masonry, sidebar_ledger_plus_chart, split_hero_plus_menu_sections, kanban_columns, editorial_masthead_plus_index.",
    )
    color_palette: str = Field(
        default="",
        max_length=240,
        description="60-30-10 color palette with exact hex codes tailored to the domain (avoid repeating default dark slate).",
    )
    typography_pairing: str = Field(
        default="",
        max_length=180,
        description="Distinct offline system/editorial font-family pairing (display vs body vs tabular mono).",
    )
    hero_treatment: str = Field(
        default="",
        max_length=200,
        description="How the opening viewport is structured (split typographic, full-bleed band, minimal masthead, compact workspace header, etc.).",
    )
    collection_pattern: str = Field(
        default="",
        max_length=200,
        description="How domain records are presented (visual case-study tiles with SVG covers, ledger table, timeline, kanban lanes, magazine rows, menu list — NOT always identical bordered boxes).",
    )
    crud_placement: str = Field(
        default="",
        max_length=200,
        description="Where Edit/Delete/Create actions live cleanly (e.g. inside detail drawer or subtle Manage mode for portfolios/galleries, inline row actions for trackers/tables).",
    )
    signature_detail: str = Field(
        default="",
        max_length=200,
        description="One distinctive visual craft detail (e.g. inline SVG geometric art, hairline editorial rules, interactive SVG chart, alternating band rhythm, split sticky index).",
    )
    avoid_patterns: list[str] = Field(default_factory=list, max_length=10)


class ArchitectureContract(StrictModel):
    title: str = Field(min_length=3, max_length=120)
    summary: str = Field(min_length=10, max_length=1_000)
    audience: str = Field(min_length=3, max_length=300)
    design_direction: DesignDirection | None = None
    pages: list[str] = Field(min_length=1, max_length=20)
    entities: list[EntityContract] = Field(min_length=1, max_length=20)
    api_operations: list[ApiOperation] = Field(min_length=1, max_length=60)
    acceptance_checks: list[str] = Field(min_length=1, max_length=30)
    assumptions: list[str] = Field(default_factory=list, max_length=20)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=10)
    batches: list[GenerationBatch] = Field(default_factory=list, max_length=6)



Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class PlanDecision(StrictModel):
    expected_plan_hash: Digest
    approved: bool = Field(strict=True)
    revise: bool = Field(default=False, strict=True)
    feedback: str | None = Field(default=None, max_length=2000)
    edited_plan: ArchitectureContract | None = None

    @model_validator(mode="after")
    def validate_choice(self):
        if self.approved and self.revise:
            raise ValueError("Conflicting plan decision")
        return self


class PreviewStart(StrictModel):
    candidate_id: UUID
    source_hash: Digest


class AssignmentProof(StrictModel):
    run_authorization_grant: str = Field(min_length=20, max_length=500, repr=False)


class StopProof(StrictModel):
    stop_authorization: str = Field(min_length=20, max_length=500, repr=False)


class CommandAck(StrictModel):
    command_id: UUID
    run_id: UUID
    status: Literal["pending", "applied", "failed"]
    idempotent_replay: bool


class PreviewView(PreviewStart):
    run_id: UUID
    status: Literal["not_started","starting","running","stopping","stopped","expired","failed"]
    expires_at: str | None
    error_code: str | None


class Cancellation(StrictModel):
    command_id: UUID
    delivery: Literal["pending","applied","failed"]
    cleanup_status: Literal["pending","complete","failed"]


class RunView(StrictModel):
    run_id: UUID
    project_id: UUID
    status: Literal["pending","running","awaiting_user_approval","completed","failed","cancelled"]
    base_revision: UUID
    candidate_id: UUID | None
    source_hash: Digest | None
    revision_id: UUID | None
    phase: str | None
    plan: ArchitectureContract | None
    plan_hash: Digest | None
    agent_available: bool
    cancellation: Cancellation | None
    preview: PreviewView | None


class EventRecord(StrictModel):
    run_id: UUID
    sequence: int
    stage: str
    state: str
    message: str
    timestamp: datetime
    metadata: dict[str, str | int | bool]


class EventPage(StrictModel):
    events: list[EventRecord]
    next_after: int
