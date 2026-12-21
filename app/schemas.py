from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUPPORTED_STACK = "vue-fastapi-postgres"
UNSUPPORTED_STACK_MESSAGE = (
    "I can currently generate projects using a Vue.js 3 (Vite) frontend and a FastAPI "
    "backend with PostgreSQL. Please submit a request for that stack."
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunRequest(StrictModel):
    project_id: str = Field(min_length=1, max_length=100)
    base_revision: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=10, max_length=12_000)
    compliance_region: Literal["auto", "india", "europe", "both", "global"] = "auto"


class ReviewDecision(StrictModel):
    approved: bool
    feedback: str | None = Field(default=None, max_length=2_000)


class SupervisorOutput(BaseModel):
    summary: str = Field(min_length=5, max_length=1_000)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=10)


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


class FilePatch(StrictModel):
    path: str = Field(min_length=1, max_length=240)
    operation: Literal["upsert"] = "upsert"
    content: str = Field(max_length=150_000)


class CodeBundle(StrictModel):
    files: list[FilePatch] = Field(min_length=1, max_length=30)
    summary: str = Field(min_length=3, max_length=1_000)

    @model_validator(mode="after")
    def validate_total_size_and_unique_paths(self) -> CodeBundle:
        if len({file.path for file in self.files}) != len(self.files):
            raise ValueError("A candidate cannot contain duplicate file paths")
        if sum(len(file.content.encode("utf-8")) for file in self.files) > 500_000:
            raise ValueError("Candidate content exceeds the 500 KB run limit")
        return self


class BatchFile(BaseModel):
    path: str = Field(min_length=1, max_length=240)
    content: str = Field(max_length=150_000)
    operation: Literal["upsert"] = "upsert"


class BatchFileBundle(BaseModel):
    files: list[BatchFile] = Field(min_length=1, max_length=25)
    summary: str = Field(default="Generated batch files", max_length=1_000)

    @model_validator(mode="after")
    def validate_batch_size_and_unique_paths(self) -> BatchFileBundle:
        cleaned_paths = [f.path.strip().lstrip("./") for f in self.files]
        if len(set(cleaned_paths)) != len(cleaned_paths):
            raise ValueError("Batch contains duplicate file paths")
        if sum(len(file.content.encode("utf-8")) for file in self.files) > 400_000:
            raise ValueError("Batch content exceeds the 400 KB per-batch limit")
        return self


class HunkPatch(StrictModel):
    """Targeted search-and-replace hunk for preserving unrelated edits in existing files."""

    path: str = Field(min_length=1, max_length=240)
    search: str = Field(min_length=1, max_length=50_000)
    replace: str = Field(max_length=50_000)


class HunkPatchBundle(StrictModel):
    summary: str = Field(min_length=3, max_length=1_000)
    patches: list[HunkPatch] = Field(min_length=1, max_length=40)


def apply_hunk_patches(
    existing_by_path: dict[str, str],
    patches: list[HunkPatch],
) -> dict[str, str]:
    """Apply unambiguous search-and-replace hunks; raise ValueError on missing/ambiguous targets."""
    updated: dict[str, str] = {}
    for patch in patches:
        path = patch.path.strip().lstrip("./")
        current = updated.get(path, existing_by_path.get(path))
        if current is None:
            raise ValueError(f"Cannot apply hunk patch: file not found ({path})")
        occurrences = current.count(patch.search)
        if occurrences == 0:
            raise ValueError(f"Cannot apply hunk patch: search block not found in {path}")
        if occurrences > 1:
            raise ValueError(f"Cannot apply hunk patch: search block matched {occurrences} times in {path}")
        updated[path] = current.replace(patch.search, patch.replace, 1)
    return updated


class ManualCheck(StrictModel):
    action: str = Field(min_length=3, max_length=300)
    expected_result: str = Field(min_length=3, max_length=300)


class TestAgentOutput(StrictModel):
    manual_checks: list[ManualCheck] = Field(min_length=1, max_length=30)


class QualityFinding(StrictModel):
    severity: Literal["blocking", "warning", "info"]
    path: str
    line: int = Field(ge=1)
    finding: str = Field(min_length=3, max_length=500)


class QualityReview(StrictModel):
    findings: list[QualityFinding] = Field(default_factory=list, max_length=50)
    summary: str = Field(min_length=3, max_length=1_000)


class RunAcceptedResponse(StrictModel):
    run_id: str
    status: str
    idempotent_replay: bool = False


class EventRecord(StrictModel):
    run_id: str
    sequence: int
    stage: str
    state: str
    message: str
    timestamp: str
    metadata: dict[str, str | int | bool] = Field(default_factory=dict)


class PlanApprovalBody(StrictModel):
    approved: bool
    revise: bool = False
    feedback: str | None = Field(default=None, max_length=2_000)
    edited_plan: ArchitectureContract | None = None


class CandidateReviewBody(StrictModel):
    approved: bool
    request_changes: bool = False
    feedback: str | None = Field(default=None, max_length=2_000)
