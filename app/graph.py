from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from typing import Any, Awaitable, Callable, TypedDict, TypeVar

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel

from app import prompts
from app.demo import DemoFixtureModel, is_demo
from app.adapters.build_provider import BuildProvider, StaticBuildProvider
from app.adapters.models import BuildRequest, CandidateSnapshotPayload, compute_source_hash
from app.adapters.tracing import RedactedTracer
from app.checkpoints import BatchCheckpointStore
from app.compliance import format_compliance_prompt_block, resolve_compliance_profile
from app.policy import (
    validate_candidate_paths,
    validate_dependency_manifest,
    validate_patch_path,
)
from app.schemas import (
    ArchitectureContract,
    BatchFileBundle,
    CodeBundle,
    QualityReview,
    SupervisorOutput,
    TestAgentOutput,
)

ProgressCallback = Callable[
    [str, str, str, str, dict[str, str | int | bool] | None], Awaitable[None]
]
_PROGRESS_INTERVAL_SECONDS = 10
_OutputT = TypeVar("_OutputT", bound=BaseModel)

_FASTAPI_ROUTE_RE = re.compile(r"@(?:app|router)\.(?:get|post|put|patch|delete)\([^\n)]+\)")
_TS_EXPORT_RE = re.compile(r"export\s+(?:async\s+)?(?:function|const|interface|type|class)\s+[A-Za-z0-9_]+")

DEFAULT_GENERATION_BATCHES: list[dict[str, Any]] = [
    {
        "id": "batch_1_backend",
        "label": "FastAPI backend, Pydantic v2 schemas, CORS, seed & tests",
        "paths": [
            "backend/requirements.txt",
            "backend/app/schemas.py",
            "backend/app/main.py",
            "backend/migrations/README.md",
            "backend/seed.py",
            "backend/tests/test_api.py",
            "README.md",
        ],
        "notes": "Include CORSMiddleware allowing http://localhost:5173, GET /health, /api/v1/... CRUD, and privacy endpoints if active.",
    },
    {
        "id": "batch_2_frontend_core",
        "label": "Vue 3 + Vite + TypeScript config, API service & router",
        "paths": [
            "frontend/package.json",
            "frontend/index.html",
            "frontend/vite.config.ts",
            "frontend/tsconfig.json",
            "frontend/src/main.ts",
            "frontend/src/services/api.ts",
            "frontend/src/router.ts",
        ],
        "notes": "Use import.meta.env.VITE_API_BASE_URL for native fetch calls matching Batch 1 /api/v1/... routes.",
    },
    {
        "id": "batch_3_frontend_ui",
        "label": "Vue 3 pages/components & self-contained live preview.html",
        "paths": [
            "frontend/src/App.vue",
            "frontend/preview.html",
        ],
        "notes": "Use <script setup lang='ts'>, execute contract.design_direction with bespoke visual layout, full visible WCAG 2.1 AA accessibility, active DPDP/GDPR controls, and self-contained preview.html.",
    },
]


_DESIGN_ARCHETYPES: dict[str, list[dict[str, Any]]] = {
    "portfolio": [
        {
            "archetype": "editorial_portfolio",
            "theme_mode": "editorial_paper",
            "layout_structure": "asymmetric_hero_plus_editorial_case_study_grid_and_detail_drawer",
            "color_palette": "60% #f7f5f0 warm paper, 30% #ebe6dc stone surface & #1d1c1a ink, 10% #b44c2e burnt sienna accent",
            "typography_pairing": "Georgia, 'Iowan Old Style', serif (display) + system-ui, -apple-system, sans-serif (body) + Consolas, monospace (index numbers)",
            "hero_treatment": "Left-aligned oversized serif headline with concise bio & availability note on the right, hairline divider below",
            "collection_pattern": "Alternating 2-column & wide-feature case-study tiles with bespoke inline SVG geometric poster artwork (no static pill clutter)",
            "crud_placement": "Click any project to open Case Study Detail Drawer with Edit/Delete; subtle header/toolbar 'Manage Projects' toggle for adding new work",
            "signature_detail": "Bespoke inline SVG abstract cover art per project plus editorial index numbers (01, 02, 03)",
            "avoid_patterns": ["top KPI counter boxes", "bright blue Edit / red Delete buttons on every card", "dark slate SaaS template", "pill badge clutter"],
        },
        {
            "archetype": "swiss_gallery_portfolio",
            "theme_mode": "light",
            "layout_structure": "swiss_masthead_plus_hairline_work_index_and_split_preview",
            "color_palette": "60% #ffffff crisp canvas, 30% #f2f2f0 surface & #111111 ink, 10% #0f4c5c deep teal accent",
            "typography_pairing": "'Helvetica Neue', Arial, system-ui, sans-serif (display & body, tight tracking) + ui-monospace, Consolas, monospace (years/indices)",
            "hero_treatment": "Bold architectural typographic masthead paired with a single inline SVG geometric mark and concise 2-line practice statement",
            "collection_pattern": "Clean Swiss hairline-divided project rows expanding or opening into a rich split detail modal with SVG showcase art",
            "crud_placement": "Keep index rows ultra-clean; Edit/Delete inside project detail modal + understated '+ Add Work' action",
            "signature_detail": "Architectural 1px grid hairlines with subtle hover inversion and tabular year column",
            "avoid_patterns": ["KPI stat cards", "rounded box grid", "loud red/blue CRUD buttons on cards", "dark neon accents"],
        },
        {
            "archetype": "noir_studio_portfolio",
            "theme_mode": "high_craft_dark",
            "layout_structure": "full_bleed_typographic_hero_plus_bento_showcase_and_drawer",
            "color_palette": "60% #111214 charcoal canvas, 30% #1b1d21 surface & #f3f1ed warm off-white ink, 10% #d6a45b brushed brass accent",
            "typography_pairing": "Georgia, 'Palatino Linotype', serif (display) + system-ui, sans-serif (body) + ui-monospace, monospace (tabular meta)",
            "hero_treatment": "Minimalist centered or asymmetric high-contrast serif headline over subtle inline SVG line-art motif",
            "collection_pattern": "Asymmetric bento showcase (1 hero wide tile + 2 half tiles) with atmospheric SVG compositions and hover reveal caption",
            "crud_placement": "Manage/Edit/Delete tucked cleanly inside the project Case Study drawer and a subtle 'Studio Mode' toggle",
            "signature_detail": "Brushed brass accent hairline dividers and full-height bento showcase rhythm",
            "avoid_patterns": ["bright blue/red buttons", "TOTAL PROJECTS counter strip", "generic #0f172a slate SaaS dashboard", "magenta focus outlines"],
        },
    ],
    "hospitality": [
        {
            "archetype": "warm_hospitality",
            "theme_mode": "warm_light",
            "layout_structure": "split_hero_plus_curated_category_sections_and_order_drawer",
            "color_palette": "60% #faf7f2 linen canvas, 30% #f0eae0 parchment & #26201a espresso ink, 10% #2f5233 botanical forest green accent",
            "typography_pairing": "Georgia, 'Palatino Linotype', serif (display) + 'Segoe UI', system-ui, sans-serif (body)",
            "hero_treatment": "50/50 split opening with welcoming serif headline, hours/location note, and bespoke inline SVG botanical/culinary vignette",
            "collection_pattern": "Two-column restaurant menu layout grouped by course with hairline leaders and right-aligned tabular pricing",
            "crud_placement": "Interactive slide-over Cart/Order drawer for guests; subtle footer/toolbar 'Edit Menu' toggle for staff CRUD",
            "signature_detail": "Classic dotted/hairline leader lines connecting dish titles to tabular prices",
            "avoid_patterns": ["dashboard KPI boxes", "admin CRUD buttons on menu items", "cold tech-blue slate palette"],
        },
    ],
    "editorial": [
        {
            "archetype": "magazine_journal",
            "theme_mode": "editorial_paper",
            "layout_structure": "editorial_masthead_plus_lead_feature_and_two_column_index",
            "color_palette": "60% #fcfbf8 bright paper, 30% #ede9e0 subtle tint & #1b1b18 ink, 10% #7a2e2e burgundy accent",
            "typography_pairing": "Georgia, 'Times New Roman', serif (headlines & lead prose) + system-ui, sans-serif (UI controls & metadata)",
            "hero_treatment": "Centered newspaper/journal masthead with crisp double hairline rule and prominent featured lead article",
            "collection_pattern": "Editorial reading list with crisp unboxed metadata (`Category · Date · Read time`) and clean SVG header graphics",
            "crud_placement": "Full article reader modal with subtle Edit/Remove controls inside the reader or 'Write Entry' composer button",
            "signature_detail": "Double-ruled editorial masthead and comfortable 65ch article typography",
            "avoid_patterns": ["KPI metric strip", "4-column bordered card grid", "pill badge stacks above titles"],
        },
    ],
    "workspace": [
        {
            "archetype": "kanban_workspace",
            "theme_mode": "light",
            "layout_structure": "compact_command_bar_plus_kanban_swimlanes_and_focus_drawer",
            "color_palette": "60% #f6f7f9 cool neutral canvas, 30% #ffffff lane surfaces & #18181b ink, 10% #2563eb cobalt accent",
            "typography_pairing": "'Segoe UI', system-ui, -apple-system, sans-serif (UI) + ui-monospace, Consolas, monospace (dates & counts)",
            "hero_treatment": "Compact single-row workspace bar with title, quick inline add trigger, and view switcher (Board / List)",
            "collection_pattern": "3-column Kanban swimlanes (or switchable Agenda list) with priority text tags and smooth state-move controls",
            "crud_placement": "Quick-add bar at top of lane + click card to open slide-over detail editor with Delete confirmation",
            "signature_detail": "Dual Board / List toggle and calm single-level lane elevation without nested borders",
            "avoid_patterns": ["oversized marketing hero", "giant red/blue buttons on every card", "decorative pulsing dots"],
        },
    ],
    "finance": [
        {
            "archetype": "precision_ledger",
            "theme_mode": "light",
            "layout_structure": "slim_sidebar_or_top_tabs_plus_svg_chart_and_hairline_ledger_table",
            "color_palette": "60% #f8fafc porcelain canvas, 30% #ffffff panels & #0f172a ink, 10% #0d7a5f emerald-teal accent",
            "typography_pairing": "'Segoe UI', system-ui, sans-serif (UI) + ui-monospace, Consolas, monospace (tabular-nums amounts)",
            "hero_treatment": "Crisp compact title row with period selector, primary '+ Record Entry' action, and clean unboxed tabular summary strip",
            "collection_pattern": "Inline SVG horizontal bar/donut category breakdown paired with a clean hairline-divided ledger table",
            "crud_placement": "Clean compact Edit / Delete text-icon actions in each ledger row plus quick-entry modal",
            "signature_detail": "Real interactive inline SVG category spending chart updating live with every record change",
            "avoid_patterns": ["bulky card grid for financial rows", "garish neon colors", "unaligned non-tabular numbers"],
        },
    ],
    "storefront": [
        {
            "archetype": "botanical_storefront",
            "theme_mode": "warm_light",
            "layout_structure": "editorial_split_hero_plus_featured_collection_and_cart_drawer",
            "color_palette": "60% #f5f4f0 chalk canvas, 30% #e9e6de neutral surface & #1f2421 deep moss ink, 10% #3d6b4f sage-forest accent",
            "typography_pairing": "Georgia, 'Iowan Old Style', serif (display) + system-ui, sans-serif (body & pricing)",
            "hero_treatment": "Split showcase highlighting one flagship item with custom inline SVG product silhouette and calm Shop Collection CTA",
            "collection_pattern": "Open borderless gallery grid resting on soft tinted frames with title + tabular price below and click-to-inspect drawer",
            "crud_placement": "Slide-over Shopping Bag drawer for customers; understated 'Inventory' toggle in footer/toolbar for CRUD",
            "signature_detail": "Gallery-clean borderless product framing with crisp hover scale and live subtotal drawer",
            "avoid_patterns": ["admin KPI stat row", "red Delete buttons on storefront cards", "heavy rounded card borders"],
        },
    ],
    "landing": [
        {
            "archetype": "studio_landing",
            "theme_mode": "light",
            "layout_structure": "bold_editorial_hero_plus_alternating_bands_numbered_list_and_cta",
            "color_palette": "60% #ffffff white canvas, 30% #f3f4f6 architectural tint & #141414 charcoal ink, 10% #c2410c terracotta accent",
            "typography_pairing": "'Segoe UI', 'Helvetica Neue', Arial, sans-serif (display bold, tight tracking) + system-ui, sans-serif (body)",
            "hero_treatment": "Dominant left-aligned display headline with balanced subcopy, 1 primary CTA, and structured inline SVG visual composition",
            "collection_pattern": "Alternating editorial sections: numbered capability list (01. / 02. / 03.), timeline/schedule rows, and compact interactive RSVP/inquiry form",
            "crud_placement": "Public-facing layout first; interactive submissions/registrations managed in a clean tabbed panel or drawer",
            "signature_detail": "Strong typographic scale rhythm alternating crisp white and soft architectural tint full-width bands",
            "avoid_patterns": ["generic CRUD dashboard", "floating KPI boxes in hero", "equal-weight rival CTAs"],
        },
    ],
}


def _suggest_design_direction_hint(prompt: str, run_id: str) -> dict[str, Any]:
    """Pick a fresh, domain-appropriate visual archetype hint rotated deterministically per run."""
    text = (prompt or "").lower()
    if any(k in text for k in ("portfolio", "designer", "photographer", "resume", "cv", "case stud", "personal site")):
        genre = "portfolio"
    elif any(k in text for k in ("restaurant", "cafe", "coffee", "bakery", "menu", "hotel", "bistro", "kitchen", "catering")):
        genre = "hospitality"
    elif any(k in text for k in ("blog", "journal", "magazine", "article", "recipe", "wiki", "reading", "book", "docs", "notes")):
        genre = "editorial"
    elif any(k in text for k in ("expense", "budget", "finance", "invoice", "accounting", "ledger", "revenue", "salary", "analytics", "inventory", "tracker")):
        genre = "finance"
    elif any(k in text for k in ("task", "todo", "kanban", "habit", "planner", "sprint", "project board", "checklist", "study", "schedule")):
        genre = "workspace"
    elif any(k in text for k in ("shop", "store", "ecommerce", "e-commerce", "catalog", "product", "boutique", "marketplace", "cart")):
        genre = "storefront"
    else:
        genre = "landing"

    options = _DESIGN_ARCHETYPES[genre]
    digest = hashlib.sha256(f"{run_id}:{genre}".encode("utf-8")).digest()
    chosen = dict(options[digest[0] % len(options)])
    chosen["detected_genre"] = genre
    return chosen


class AgentState(TypedDict, total=False):
    run_id: str
    project_id: str
    base_revision: str
    prompt: str
    stack: str
    compliance_profile: dict[str, Any]
    status: str
    supervisor_summary: str
    clarifying_questions: list[str]
    plan: dict[str, Any]
    plan_command_id: str
    plan_approved: bool
    plan_revise: bool
    candidate: list[dict[str, str]]
    source_hash: str
    approved_source_hash: str
    build_id: str
    completed_batches: list[str]
    checkpoint_file: str
    verification: dict[str, Any]
    manual_checks: list[dict[str, str]]
    quality_review: dict[str, Any]
    repair_count: int
    review_approved: bool
    review_revise: bool
    feedback: str
    error_category: str
    export_eligible: bool
    candidate_id: str
    committed_revision: str


async def _emit(
    callback: ProgressCallback,
    state: AgentState,
    stage: str,
    status: str,
    message: str,
    metadata: dict[str, str | int | bool] | None = None,
) -> None:
    if is_demo(state.get("prompt", "")):
        message = "[DEMO fixture; no inference] " + message
        metadata = dict(metadata or {}, mode="deterministic_demo")
    await callback(state["run_id"], stage, status, message, metadata)


async def _invoke_with_progress(
    model: Any,
    callback: ProgressCallback,
    state: AgentState,
    stage: str,
    status: str,
    message: str,
    role: str,
    instructions: str,
    context: str,
    schema: type[_OutputT],
    use_coding_llm: bool = False,
) -> _OutputT:
    if is_demo(state.get("prompt", "")):
        await _emit(callback, state, stage, status,
                    f"Using versioned QuickNotes fixture for {role}; no agent inference.")
        return await DemoFixtureModel().generate(role, instructions, context, schema)
    stop_event = asyncio.Event()

    async def report_progress() -> None:
        try:
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=_PROGRESS_INTERVAL_SECONDS)
                    return
                except asyncio.TimeoutError:
                    if not stop_event.is_set():
                        await _emit(callback, state, stage, status, message)
        except asyncio.CancelledError:
            return
        except Exception:
            return

    async def status_hook(tag: str, formatted: str) -> None:
        await _emit(callback, state, stage, status, formatted, {"router_event": tag})

    heartbeat = asyncio.create_task(report_progress())
    try:
        if (use_coding_llm or getattr(getattr(model, "settings", None), "agent_model_provider", "") == "gemini") and hasattr(model, "invoke_gemini_with_resilience"):
            return await model.invoke_gemini_with_resilience(
                role,
                instructions,
                context,
                schema,
                status_hook=status_hook,
            )
        if not use_coding_llm and hasattr(model, "invoke_local"):
            return await model.invoke_local(role, instructions, context, schema)
        return await model.generate(role, instructions, context, schema)
    finally:
        stop_event.set()
        heartbeat.cancel()
        try:
            await heartbeat
        except (asyncio.CancelledError, Exception):
            pass


def _json_context(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), default=str)


def _merge_candidate(
    existing: list[dict[str, str]],
    patches: list[dict[str, str]],
) -> list[dict[str, str]]:
    by_path = {item["path"]: item for item in existing}
    for patch in patches:
        by_path[patch["path"]] = patch
    return sorted(by_path.values(), key=lambda item: item["path"])


def _normalize_and_validate_files(raw_files: list[Any]) -> list[dict[str, str]]:
    """Normalize leading ./ prefixes and validate POSIX paths.

    Note: Dependency manifest JSON/allowlist errors are intentionally NOT fatal here —
    they are reported by verify_candidate() during Testing so the Debugging agent can
    repair an empty or malformed package.json/requirements.txt instead of aborting the run.
    """
    normalized_items: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_files:
        raw_path = str(item.path).strip()
        if raw_path.startswith("./"):
            raw_path = raw_path[2:]
        clean_path = validate_patch_path(raw_path)
        if clean_path in seen:
            continue
        seen.add(clean_path)
        content = str(item.content)
        normalized_items.append({"path": clean_path, "content": content})
    validate_candidate_paths([entry["path"] for entry in normalized_items])
    return normalized_items


def _resolve_generation_batches(plan: dict[str, Any]) -> list[dict[str, Any]]:
    raw_batches = plan.get("batches")
    valid_batches: list[dict[str, Any]] = []
    if isinstance(raw_batches, list) and raw_batches:
        for idx, batch in enumerate(raw_batches):
            if not isinstance(batch, dict):
                continue
            paths = []
            for p in batch.get("paths") or []:
                try:
                    raw_p = str(p).strip()
                    if raw_p.startswith("./"):
                        raw_p = raw_p[2:]
                    paths.append(validate_patch_path(raw_p))
                except ValueError:
                    continue
            if not paths:
                continue
            batch_id = re.sub(r"[^a-z0-9_-]", "_", str(batch.get("id") or f"batch_{idx + 1}").lower())
            valid_batches.append(
                {
                    "id": batch_id[:40] or f"batch_{idx + 1}",
                    "label": str(batch.get("label") or f"Batch {idx + 1}")[:120],
                    "paths": list(dict.fromkeys(paths)),
                    "notes": str(batch.get("notes") or "")[:400],
                }
            )
    if not valid_batches:
        valid_batches = [dict(b, paths=list(b["paths"])) for b in DEFAULT_GENERATION_BATCHES]

    all_planned_paths = {p for b in valid_batches for p in b["paths"]}
    if "frontend/preview.html" not in all_planned_paths:
        valid_batches[-1]["paths"].append("frontend/preview.html")
    # One file bounds output work; path-derived IDs survive plan batch regrouping.
    bounded = []
    seen = set()
    for batch in valid_batches:
        for path in batch["paths"]:
            if path in seen:
                continue
            seen.add(path)
            bounded.append(dict(batch, id="file_" + hashlib.sha256(path.encode()).hexdigest()[:32],
                                label=path, paths=[path]))
    return bounded


def _generation_context(state, batch, profile, compliance_block, files_by_path, feedback):
    # Keep every architecture requirement; omit the duplicated full batch schedule.
    contract = {k: v for k, v in state["plan"].items() if k != "batches"}
    return _json_context(dict(
        prompt=state["prompt"], contract=contract, batch=batch,
        compliance_profile={"region": profile["region"]}, compliance_rules=compliance_block,
        existing_files_summary=_summarize_existing_files(files_by_path),
        review_feedback=feedback, return_only_changed_files=False,
        output_requirement="Return exactly the requested paths with complete file contents. Never omit or truncate a file.",
    ))


def _validate_batch_files(bundle, batch):
    files = _normalize_and_validate_files(bundle.files)
    if {f["path"] for f in files} != set(batch["paths"]):
        raise ValueError("Incomplete or unexpected generation batch paths; batch discarded")
    return files


def _completed_file_paths(checkpoint):
    # Only successful saved responses can justify skipping legacy grouped batches.
    return {p for batch_id in checkpoint.get("completed_batches", [])
            for p in checkpoint.get("batch_responses", {}).get(batch_id, {}).get("file_paths", [])
            if p in checkpoint.get("files", {})}


def _summarize_existing_files(files_by_path: dict[str, str]) -> list[dict[str, Any]]:
    """Build compact signatures of prior batches so Gemini keeps routes & imports aligned."""
    summaries: list[dict[str, Any]] = []
    for path in sorted(files_by_path):
        content = files_by_path[path]
        entry: dict[str, Any] = {"path": path, "bytes": len(content.encode("utf-8"))}
        if path.endswith(".py"):
            routes = _FASTAPI_ROUTE_RE.findall(content)
            if routes:
                entry["routes"] = routes[:25]
        elif path.endswith((".ts", ".js")):
            exports = _TS_EXPORT_RE.findall(content)
            if exports:
                entry["exports"] = exports[:20]
        summaries.append(entry)
    return summaries


def _select_failing_files(
    candidate_by_path: dict[str, str],
    failed_checks: list[dict[str, Any]],
    blocking_findings: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Send ONLY the failing files + traceback details to Debugger to keep context tight."""
    targets: set[str] = set()
    for finding in blocking_findings:
        path = str(finding.get("path") or "")
        if path in candidate_by_path:
            targets.add(path)
    for check in failed_checks:
        name = str(check.get("name") or "")
        detail = str(check.get("detail") or "")
        if name.startswith("dependencies:"):
            target = name.split(":", 1)[1]
            if target in candidate_by_path:
                targets.add(target)
        if name in {"preview_safety", "preview_quality", "accessibility_wcag_aa"} or name.startswith("privacy_compliance"):
            if "frontend/preview.html" in candidate_by_path:
                targets.add("frontend/preview.html")
        for path in candidate_by_path:
            if path in detail:
                targets.add(path)
    if not targets:
        for fallback in ("frontend/preview.html", "backend/app/main.py", "frontend/package.json"):
            if fallback in candidate_by_path:
                targets.add(fallback)
    return [
        {"path": path, "content": candidate_by_path[path]}
        for path in sorted(targets)
    ]


def _compact_quality_files(candidate: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Provide lightweight file previews to local Ollama Quality Agent (zero cloud quota)."""
    items: list[dict[str, Any]] = []
    for f in candidate:
        content = f["content"]
        items.append(
            {
                "path": f["path"],
                "line_count": content.count("\n") + 1,
                "excerpt": content[:2400] + ("\n/* ...truncated... */" if len(content) > 2400 else ""),
            }
        )
    return items


def build_graph(
    model: Any,
    progress: ProgressCallback,
    max_repairs: int,
    checkpointer: Any,
    checkpoint_store: BatchCheckpointStore | None = None,
    build_provider: BuildProvider | None = None,
    tracer: RedactedTracer | None = None,
    persistence: Any | None = None,
) -> Any:
    """Build the hybrid six-agent LangGraph pipeline with SQLite + per-batch JSON checkpoints."""
    active_build_provider = build_provider or StaticBuildProvider()
    remote = persistence is not None and persistence.mode == "remote"

    def _trace(
        state: AgentState,
        node: str,
        status: str,
        started_monotonic: float,
        *,
        build_id: str = "",
        error_category: str = "",
    ) -> None:
        if tracer is None:
            return
        meta = getattr(model, "last_call_meta", {}) or {}
        tracer.record_span(
            run_id=state["run_id"],
            project_id=state.get("project_id", ""),
            revision=state.get("base_revision", ""),
            node=node,
            status=status,
            started_monotonic=started_monotonic,
            model="quicknotes-fixture-v1 (no inference)" if is_demo(state.get("prompt", "")) else str(meta.get("model") or getattr(model, "model_name", "")),
            build_id=build_id or state.get("build_id", ""),
            repair_count=int(state.get("repair_count", 0)),
            error_category=error_category,
        )

    def _active_profile(state: AgentState) -> dict[str, Any]:
        return state.get("compliance_profile") or resolve_compliance_profile(state.get("prompt", ""), "auto")

    async def supervisor(state: AgentState) -> dict[str, Any]:
        source = []
        if remote:
            manifest = await persistence.get_project_manifest(state["project_id"], state["base_revision"])
            if (manifest.project_id != state["project_id"] or manifest.revision_id != state["base_revision"]
                    or len(manifest.files) > 1000):
                raise ValueError("Workspace manifest mismatch")
            groups = []
            size = 0
            for entry in manifest.files:
                if not groups or len(groups[-1]) == 25 or size + entry.size_bytes > 300_000:
                    groups.append([])
                    size = 0
                groups[-1].append(entry.path)
                size += entry.size_bytes
            for paths in groups:
                batch = await persistence.get_files(state["project_id"], state["base_revision"], paths)
                if sorted(f.path for f in batch) != sorted(paths):
                    raise ValueError("Workspace source incomplete")
                source.extend({"path": f.path, "content": f.content} for f in batch)
            if (source or manifest.source_hash) and compute_source_hash(source) != manifest.source_hash:
                raise ValueError("Workspace source mismatch")
        started = time.monotonic()
        profile = _active_profile(state)
        adapter_mode = getattr(model, "mode", "custom")
        await _emit(
            progress,
            state,
            "supervisor",
            "planning",
            f"Supervisor (configured agent model) is reviewing the request ({profile['label']}).",
            {"adapter": str(adapter_mode), "region": str(profile["region"])},
        )
        # Lightweight JSON routing + active compliance rules only (never raw generated files).
        result = await _invoke_with_progress(
            model,
            progress,
            state,
            "supervisor",
            "planning",
            "Supervisor is still scoping the request.",
            "supervisor",
            prompts.SUPERVISOR,
            f"PRIMARY_USER_REQUEST (build THIS exact app — never change the topic or invent a users table unless asked):\n{state['prompt']}\n\n{format_compliance_prompt_block(profile)}",
            SupervisorOutput,
            use_coding_llm=False,
        )
        _trace(state, "supervisor", "completed", started)
        return {
            "compliance_profile": profile,
            "supervisor_summary": result.summary,
            **({"candidate": source} if remote else {}),
            "clarifying_questions": result.clarifying_questions,
            "status": "planning",
        }

    async def architect(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        profile = _active_profile(state)
        is_revision = bool(state.get("plan_revise"))
        await _emit(
            progress,
            state,
            "architecture",
            "planning",
            "Refining architecture contract with your additional requirements."
            if is_revision
            else f"Architecture agent (configured agent model) is planning complex contract & batches ({profile['label']}).",
        )
        design_hint = _suggest_design_direction_hint(state["prompt"], state["run_id"])
        plan_context: dict[str, Any] = {
            "PRIMARY_USER_REQUEST": state["prompt"],
            "prompt": state["prompt"],
            "domain_rule": (
                "EVERY page, entity, DB table, visual section, control, and route MUST belong to PRIMARY_USER_REQUEST. "
                "Do NOT invent a compliance workspace, SageData, stewards, retention days, or a users table unless explicitly requested. "
                "Commit to a domain-native design_direction — do NOT default to a dark-slate CRUD dashboard with KPI cards and red/blue Edit/Delete buttons."
            ),
            "suggested_design_direction": design_hint,
            "supervisor_summary": state.get("supervisor_summary", ""),
            "clarifying_questions": state.get("clarifying_questions", []),
            "target": state["stack"],
            "compliance_profile": profile,
            "secondary_compliance_overlay": format_compliance_prompt_block(profile),
        }
        if is_revision and state.get("plan"):
            plan_context["previous_plan"] = state["plan"]
            plan_context["plan_feedback"] = state.get("feedback", "")
        plan = await _invoke_with_progress(
            model,
            progress,
            state,
            "architecture",
            "planning",
            "Architecture agent is still preparing the contract and batches.",
            "architecture",
            prompts.ARCHITECT,
            _json_context(plan_context),
            ArchitectureContract,
            use_coding_llm=False,
        )
        plan_data = plan.model_dump(mode="json")
        extra_questions = (
            list(state.get("clarifying_questions", [])) + list(profile.get("clarifying_questions", []))
        )
        if not is_revision and extra_questions:
            plan_data["clarifying_questions"] = list(
                dict.fromkeys(plan_data["clarifying_questions"] + extra_questions)
            )[:6]
        if not plan_data.get("design_direction") or not (plan_data["design_direction"].get("archetype") or "").strip():
            plan_data["design_direction"] = _suggest_design_direction_hint(state["prompt"], state["run_id"])
            plan_data["design_direction"].pop("detected_genre", None)
        if not plan_data.get("batches"):
            plan_data["batches"] = [dict(b, paths=list(b["paths"])) for b in DEFAULT_GENERATION_BATCHES]
        await _emit(
            progress,
            state,
            "plan_approval",
            "awaiting_plan",
            "Updated plan is ready for human review."
            if is_revision
            else "Plan is ready for human review.",
        )
        _trace(state, "architecture", "revised" if is_revision else "planned", started)
        return {
            "compliance_profile": profile,
            "plan": plan_data,
            "status": "awaiting_plan",
            "plan_revise": False,
            "feedback": "",
        }

    async def plan_approval(state: AgentState) -> dict[str, Any]:
        decision = interrupt({"kind": "plan_approval", "plan": state["plan"]})
        feedback = (decision.get("feedback") or "").strip()
        if decision.get("revise"):
            await _emit(
                progress,
                state,
                "plan_approval",
                "planning",
                "Refining architecture plan with your additional requirements.",
            )
            return {
                "plan_command_id": decision.get("command_id", ""),
                "plan_approved": False,
                "plan_revise": True,
                "feedback": feedback,
                "status": "planning",
            }
        if not decision.get("approved", False):
            await _emit(
                progress,
                state,
                "plan_approval",
                "rejected",
                "Plan was rejected by the reviewer.",
            )
            return {
                "plan_command_id": decision.get("command_id", ""),
                "plan_approved": False,
                "plan_revise": False,
                "feedback": feedback,
                "status": "rejected",
            }
        edited_plan = decision.get("edited_plan")
        plan = (
            ArchitectureContract.model_validate(edited_plan).model_dump(mode="json")
            if edited_plan
            else state["plan"]
        )
        await _emit(
            progress,
            state,
            "plan_approval",
            "generating",
            "Plan approved; batched code generation started.",
        )
        return {
            "plan": plan,
            "plan_command_id": decision.get("command_id", ""),
            "plan_approved": True,
            "plan_revise": False,
            "feedback": feedback,
            "status": "generating",
        }

    async def generator(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        run_id = state["run_id"]
        profile = _active_profile(state)
        compliance_block = format_compliance_prompt_block(profile)
        has_previous = bool(state.get("candidate"))
        review_feedback = (state.get("feedback") or "").strip()
        plan = state["plan"]

        # Targeted Gate 2 revision: send only existing summaries + feedback to Gemini coding LLM.
        if has_previous and review_feedback:
            await _emit(
                progress,
                state,
                "code_generation",
                "generating",
                "Applying your requested changes to project files and live preview.",
            )
            existing_map = {f["path"]: f["content"] for f in state.get("candidate", [])}
            patch_bundle = await _invoke_with_progress(
                model,
                progress,
                state,
                "code_generation",
                "generating",
                "Code-generation agent is still applying requested changes.",
                "code_generation",
                prompts.GENERATOR,
                _json_context(
                    {
                        "prompt": state["prompt"],
                        "contract": plan,
                        "compliance_profile": profile,
                        "compliance_rules": compliance_block,
                        "existing_files_summary": _summarize_existing_files(existing_map),
                        "review_feedback": review_feedback,
                        "return_only_changed_files": True,
                    }
                ),
                BatchFileBundle,
                use_coding_llm=True,
            )
            validated_patches = _normalize_and_validate_files(patch_bundle.files)
            candidate = _merge_candidate(state.get("candidate", []), validated_patches)
            if checkpoint_store:
                meta = dict(getattr(model, "last_call_meta", {}) or {})
                meta["summary"] = patch_bundle.summary
                checkpoint_store.record_batch(run_id, "revision_patch", validated_patches, meta)
            _trace(state, "code_generation", "revised", started)
            return {
                "candidate": candidate,
                "status": "verifying",
                "feedback": "",
                "review_revise": False,
            }

        # Batched initial generation with per-batch disk checkpointing under ./checkpoints/<run_id>.json
        batches = _resolve_generation_batches(plan)
        ckpt_data: dict[str, Any] = {}
        ckpt_path_str = ""
        if checkpoint_store:
            ckpt_data = checkpoint_store.initialize_if_missing(
                run_id, state["prompt"], profile, plan, batches
            )
            ckpt_path_str = str(checkpoint_store.path_for(run_id))

        files_by_path: dict[str, str] = {
            f["path"]: f["content"] for f in state.get("candidate", [])
        }
        if ckpt_data.get("files"):
            for path, content in ckpt_data["files"].items():
                files_by_path[path] = content
        completed_batches: list[str] = list(ckpt_data.get("completed_batches") or state.get("completed_batches") or [])

        total = len(batches)
        for idx, batch in enumerate(batches, start=1):
            batch_id = batch["id"]
            if batch_id in completed_batches or set(batch["paths"]).issubset(_completed_file_paths(ckpt_data)):
                await _emit(
                    progress,
                    state,
                    "code_generation",
                    "generating",
                    f"[RESUMED] Skipping completed batch {idx}/{total}: {batch['label']}.",
                    {"batch_id": batch_id, "resumed": True},
                )
                continue

            await _emit(
                progress,
                state,
                "code_generation",
                "generating",
                f"Codegen batch {idx}/{total}: {batch['label']} ({profile['label']}).",
                {"batch_id": batch_id, "batch_index": idx, "batch_total": total},
            )
            batch_started = time.monotonic()
            try:
                batch_bundle = await _invoke_with_progress(
                    model,
                    progress,
                    state,
                    "code_generation",
                    "generating",
                    f"Codegen is still building batch {idx}/{total}: {batch['label']}.",
                    "code_generation",
                    prompts.GENERATOR,
                    _generation_context(state, batch, profile, compliance_block, files_by_path, review_feedback),
                    BatchFileBundle,
                    use_coding_llm=True,
                )
                validated_batch = _validate_batch_files(batch_bundle, batch)
                for item in validated_batch:
                    files_by_path[item["path"]] = item["content"]
                if batch_id not in completed_batches:
                    completed_batches.append(batch_id)
                if checkpoint_store:
                    meta = dict(getattr(model, "last_call_meta", {}) or {})
                    meta["summary"] = batch_bundle.summary
                    checkpoint_store.record_batch(run_id, batch_id, validated_batch, meta)
                await _emit(progress, state, "code_generation", "generating",
                            f"Completed batch {idx}/{total}: {batch['label']}.",
                            {"batch_id": batch_id, "batch_index": idx, "batch_total": total,
                             "file_count": len(validated_batch), "generated_file_count": len(files_by_path),
                             "duration_ms": int((time.monotonic() - batch_started) * 1000)})
            except Exception as exc:
                if checkpoint_store:
                    checkpoint_store.mark_status(run_id, "paused", str(exc))
                raise

        # Guarantee frontend/preview.html exists so the sandboxed live preview always renders at the end.
        if "frontend/preview.html" not in files_by_path:
            await _emit(
                progress,
                state,
                "code_generation",
                "generating",
                "Generating standalone frontend/preview.html for sandboxed live preview.",
            )
            preview_bundle = await _invoke_with_progress(
                model,
                progress,
                state,
                "code_generation",
                "generating",
                "Still generating frontend/preview.html.",
                "code_generation",
                prompts.GENERATOR,
                _json_context(
                    {
                        "prompt": state["prompt"],
                        "contract": plan,
                        "design_direction": plan.get("design_direction") or _suggest_design_direction_hint(state["prompt"], run_id),
                        "batch": {
                            "id": "batch_preview_html",
                            "label": "Standalone sandboxed frontend/preview.html",
                            "paths": ["frontend/preview.html"],
                            "notes": "Build complete self-contained HTML/CSS/JS live preview executing design_direction with bespoke inline SVG artwork, zero network calls, visible WCAG 2.1 AA Accessibility dialog, and active DPDP/GDPR controls.",
                        },
                        "compliance_profile": profile,
                        "compliance_rules": compliance_block,
                        "existing_files_summary": _summarize_existing_files(files_by_path),
                        "review_feedback": review_feedback,
                    }
                ),
                BatchFileBundle,
                use_coding_llm=True,
            )
            validated_preview = _normalize_and_validate_files(preview_bundle.files)
            for item in validated_preview:
                files_by_path[item["path"]] = item["content"]
            if checkpoint_store:
                meta = dict(getattr(model, "last_call_meta", {}) or {})
                meta["summary"] = preview_bundle.summary
                checkpoint_store.record_batch(run_id, "batch_preview_html", validated_preview, meta)

        candidate = sorted(
            [{"path": path, "content": content} for path, content in files_by_path.items()],
            key=lambda item: item["path"],
        )
        validate_candidate_paths([file["path"] for file in candidate])
        if checkpoint_store:
            checkpoint_store.mark_status(run_id, "generated", None)
        _trace(state, "code_generation", "generated", started)
        return {
            "candidate": candidate,
            "completed_batches": completed_batches,
            "checkpoint_file": ckpt_path_str,
            "status": "verifying",
            "feedback": "",
            "review_revise": False,
        }

    async def tester(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        profile = _active_profile(state)
        candidate = state.get("candidate", [])
        source_hash = compute_source_hash(candidate)
        candidate_id = ""
        if remote:
            candidate_id = await persistence.save_candidate_snapshot(CandidateSnapshotPayload(
                project_id=state["project_id"], base_revision=state["base_revision"],
                run_id=state["run_id"], source_hash=source_hash, files=candidate,
                compliance_profile=profile))
        await _emit(
            progress,
            state,
            "testing",
            "verifying",
            f"Testing agent (configured agent model) is running {active_build_provider.mode} verification, WCAG 2.1 AA & privacy checks ({profile['label']}).",
        )
        build_request = BuildRequest(
                project_id=state.get("project_id", ""),
                run_id=state["run_id"],
                revision_id=state.get("base_revision", "local"),
                source_hash=source_hash,
                files=candidate,
                acceptance_checks=state["plan"]["acceptance_checks"],
                compliance_profile=profile,
                test_profile=active_build_provider.mode,
        )
        build_request._attempt = state.get("repair_count", 0)
        build_result = await active_build_provider.verify_and_build(build_request)
        verification = {
            "profile": build_result.profile,
            "passed": build_result.passed,
            "checks": build_result.checks,
            "acceptance_checks": state["plan"]["acceptance_checks"],
            "runtime_build": build_result.runtime_build,
            "database_persistence": build_result.database_persistence,
            "migration_status": build_result.migration_status,
            "health_status": build_result.health_status,
            "preview_url": build_result.preview_url,
            "build_id": build_result.build_id,
            "source_hash": source_hash,
            "candidate_id": candidate_id,
            "warning": build_result.warning,
        }
        failed_names = [check["name"] for check in verification["checks"] if not check["passed"]]
        test_plan = await _invoke_with_progress(
            model,
            progress,
            state,
            "testing",
            "verifying",
            "Testing agent is still preparing manual checks.",
            "testing",
            prompts.TESTER,
            _json_context(
                {
                    "compliance_profile": profile,
                    "compliance_rules": format_compliance_prompt_block(profile),
                    "failed_static_checks": [
                        check for check in verification["checks"] if not check["passed"]
                    ],
                    "candidate_paths": [file["path"] for file in candidate],
                }
            ),
            TestAgentOutput,
            use_coding_llm=False,
        )
        _trace(
            state,
            "testing",
            "passed" if verification["passed"] else "failed",
            started,
            build_id=build_result.build_id,
            error_category="" if verification["passed"] else ",".join(failed_names[:4]),
        )
        await _emit(
            progress,
            state,
            "testing",
            "repairing" if not verification["passed"] else "quality_review",
            "Verification checks passed; generated code was not executed."
            if verification["passed"]
            else f"Verification flagged: {', '.join(failed_names[:5])}. Entering bounded repair.",
            {"passed": verification["passed"], "repair_count": state.get("repair_count", 0)},
        )
        return {
            "verification": verification,
            "candidate_id": candidate_id,
            "source_hash": source_hash,
            "build_id": build_result.build_id,
            "manual_checks": [check.model_dump(mode="json") for check in test_plan.manual_checks],
            "status": "quality_review" if verification["passed"] else "repairing",
        }

    async def debugger(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        next_retry = state.get("repair_count", 0) + 1
        escalate_to_gemini = (next_retry >= 2 and
                              getattr(getattr(model, "local_model", model), "mode", "") != "azure_foundry")
        candidate_by_path = {file["path"]: file["content"] for file in state.get("candidate", [])}
        failed_checks = [
            check for check in state.get("verification", {}).get("checks", [])
            if not check["passed"]
        ]
        failed_names = ", ".join(str(c.get("name", "")) for c in failed_checks[:4]) or "blocking quality findings"
        blocking_findings = [
            finding for finding in state.get("quality_review", {}).get("findings", [])
            if finding["severity"] == "blocking"
        ]
        await _emit(
            progress,
            state,
            "debugging",
            "repairing",
            (
                f"Debugging retry #{next_retry} (Gemini escalation) fixing: {failed_names}."
                if escalate_to_gemini
                else f"Debugging retry #{next_retry} (configured agent model) fixing: {failed_names}."
            ),
            {"repair_count": next_retry, "escalated": escalate_to_gemini},
        )
        failing_files = _select_failing_files(candidate_by_path, failed_checks, blocking_findings)
        profile = _active_profile(state)
        context = {
            "compliance_profile": profile,
            "compliance_rules": format_compliance_prompt_block(profile),
            "failed_static_checks": failed_checks,
            "blocking_quality_findings": blocking_findings,
            "candidate_files": failing_files,
            "repair_attempt": next_retry,
            "immutable_test_files": ["backend/tests/test_api.py"],
        }
        bundle = await _invoke_with_progress(
            model,
            progress,
            state,
            "debugging",
            "repairing",
            "Debugging agent is still addressing reported findings.",
            "debugging",
            prompts.DEBUGGER,
            _json_context(context),
            BatchFileBundle,
            use_coding_llm=escalate_to_gemini,
        )
        validated_fixes = _normalize_and_validate_files(bundle.files)
        # Enforce official spec test-suite immutability: repair cannot alter existing tests
        # to hide a failure (allowed ONLY if python_syntax explicitly failed on the test file).
        test_syntax_broken = any(
            c.get("name") == "python_syntax" and "backend/tests/test_api.py" in str(c.get("detail", ""))
            for c in failed_checks
        )
        if "backend/tests/test_api.py" in candidate_by_path and not test_syntax_broken:
            filtered_fixes = [f for f in validated_fixes if f["path"] != "backend/tests/test_api.py"]
            if len(filtered_fixes) != len(validated_fixes):
                await _emit(
                    progress,
                    state,
                    "debugging",
                    "repairing",
                    "Protected original test suite: ignored Debugger modification to backend/tests/test_api.py.",
                )
            validated_fixes = filtered_fixes
        candidate = _merge_candidate(state.get("candidate", []), validated_fixes)
        if checkpoint_store and validated_fixes:
            meta = dict(getattr(model, "last_call_meta", {}) or {})
            meta["summary"] = bundle.summary
            checkpoint_store.record_batch(state["run_id"], f"debug_retry_{next_retry}", validated_fixes, meta)
        _trace(state, "debugging", "patched", started)
        return {
            "candidate": candidate,
            "source_hash": compute_source_hash(candidate),
            "approved_source_hash": "",
            "repair_count": next_retry,
            "quality_review": {},
            "status": "verifying",
        }

    async def quality(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        profile = _active_profile(state)
        await _emit(
            progress,
            state,
            "code_quality",
            "quality_review",
            "Code quality agent (configured agent model) is reviewing the candidate.",
        )
        response = await _invoke_with_progress(
            model,
            progress,
            state,
            "code_quality",
            "quality_review",
            "Code quality agent is still reviewing the candidate.",
            "code_quality",
            prompts.QUALITY,
            _json_context(
                {
                    "contract": state["plan"],
                    "compliance_profile": profile,
                    "compliance_rules": format_compliance_prompt_block(profile),
                    "candidate_files": _compact_quality_files(state.get("candidate", [])),
                    "static_verification": state.get("verification", {}),
                }
            ),
            QualityReview,
            use_coding_llm=False,
        )
        known_paths = {file["path"] for file in state.get("candidate", [])}
        findings = [
            finding.model_dump(mode="json")
            for finding in response.findings
            if finding.path in known_paths
        ]
        review = {"summary": response.summary, "findings": findings}
        blocking = any(item["severity"] == "blocking" for item in findings)
        if not blocking:
            if remote:
                await persistence.run_state(state["run_id"], "awaiting_user_approval",
                    candidate_id=state["candidate_id"], source_hash=state["source_hash"])
            await _emit(
                progress,
                state,
                "human_review",
                "awaiting_user_approval" if remote else "awaiting_review",
                "Verified candidate is ready for human review and live preview.",
            )
        _trace(
            state,
            "code_quality",
            "blocking_found" if blocking else "passed",
            started,
            error_category="blocking_quality_finding" if blocking else "",
        )
        return {
            "quality_review": review,
            "status": "repairing" if blocking else ("awaiting_user_approval" if remote else "awaiting_review"),
        }

    async def candidate_review(state: AgentState) -> dict[str, Any]:
        decision = interrupt(
            {
                "kind": "candidate_review",
                "candidate_id": state.get("candidate_id", ""),
                "source_hash": state.get("source_hash", ""),
                "candidate_files": [file["path"] for file in state.get("candidate", [])],
                "verification": state.get("verification", {}),
                "quality_review": state.get("quality_review", {}),
            }
        )
        feedback = (decision.get("feedback") or "").strip()
        if decision.get("request_changes"):
            if remote:
                await persistence.run_state(state["run_id"], "running")
            await _emit(
                progress,
                state,
                "human_review",
                "generating",
                "Applying requested changes and regenerating candidate.",
            )
            return {
                "review_approved": False,
                "review_revise": True,
                "feedback": feedback,
                "repair_count": 0,
                "quality_review": {},
                "status": "generating",
                "export_eligible": False,
            }
        approved = bool(decision.get("approved", False))
        next_status = "approved" if approved else "rejected"
        current_hash = compute_source_hash(state.get("candidate", [])) if state.get("candidate") else ""
        committed_revision = ""
        if approved and remote:
            committed_revision = await persistence.approved_revision(
                state["run_id"], state["candidate_id"], current_hash)
        if checkpoint_store:
            checkpoint_store.mark_status(state["run_id"], next_status, None)
        await _emit(
            progress,
            state,
            "human_review",
            next_status,
            "Candidate approved; source hash locked for export integrity."
            if approved
            else "Candidate was rejected by the reviewer.",
            {"source_hash": current_hash[:12]} if current_hash else None,
        )
        return {
            "review_approved": approved,
            "review_revise": False,
            "feedback": feedback,
            "status": next_status,
            "source_hash": current_hash,
            "approved_source_hash": current_hash if approved else "",
            "committed_revision": committed_revision,
            "export_eligible": bool(
                approved and state.get("verification", {}).get("runtime_build") == "passed"
            ),
        }

    async def stop_failed(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        if checkpoint_store:
            checkpoint_store.mark_status(state["run_id"], "failed", "verification_failed")
        _trace(state, "stop_failed", "failed", started, error_category="verification_failed")
        await _emit(
            progress,
            state,
            "run",
            "failed",
            "Run stopped after the bounded repair budget; the candidate was not approved.",
            {"repair_count": state.get("repair_count", 0)},
        )
        return {"status": "failed", "error_category": "verification_failed"}

    builder = StateGraph(AgentState)
    builder.add_node("supervisor", supervisor)
    builder.add_node("architect", architect)
    builder.add_node("plan_approval", plan_approval)
    builder.add_node("generator", generator)
    builder.add_node("tester", tester)
    builder.add_node("debugger", debugger)
    builder.add_node("quality", quality)
    builder.add_node("candidate_review", candidate_review)
    builder.add_node("stop_failed", stop_failed)

    builder.add_edge(START, "supervisor")
    builder.add_edge("supervisor", "architect")
    builder.add_edge("architect", "plan_approval")

    def route_plan_approval(state: AgentState) -> str:
        if state.get("plan_revise"):
            return "revise"
        return "generate" if state.get("plan_approved") else "stop"

    builder.add_conditional_edges(
        "plan_approval",
        route_plan_approval,
        {"generate": "generator", "revise": "architect", "stop": END},
    )
    builder.add_edge("generator", "tester")

    def route_verification(state: AgentState) -> str:
        if state.get("verification", {}).get("passed"):
            return "quality"
        if state.get("repair_count", 0) < max_repairs:
            return "debug"
        return "stop"

    builder.add_conditional_edges(
        "tester",
        route_verification,
        {"quality": "quality", "debug": "debugger", "stop": "stop_failed"},
    )

    def route_quality(state: AgentState) -> str:
        blocking = any(
            finding["severity"] == "blocking"
            for finding in state.get("quality_review", {}).get("findings", [])
        )
        if not blocking:
            return "review"
        if state.get("repair_count", 0) < max_repairs:
            return "debug"
        return "stop"

    builder.add_conditional_edges(
        "quality",
        route_quality,
        {"review": "candidate_review", "debug": "debugger", "stop": "stop_failed"},
    )
    builder.add_conditional_edges(
        "debugger",
        lambda state: "tester" if state.get("status") != "failed" else "stop",
        {"tester": "tester", "stop": END},
    )
    builder.add_conditional_edges(
        "candidate_review",
        lambda state: "revise" if state.get("review_revise") else "stop",
        {"revise": "generator", "stop": END},
    )
    builder.add_edge("stop_failed", END)
    return builder.compile(checkpointer=checkpointer)


async def resume_graph(graph: Any, run_id: str, decision: dict[str, Any]) -> dict[str, Any]:
    return await graph.ainvoke(
        Command(resume=decision),
        config={"configurable": {"thread_id": run_id}},
    )
