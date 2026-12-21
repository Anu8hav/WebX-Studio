# Site Studio — AI Orchestration Architecture & Status Report

**Owner:** AI Orchestration Track  
**Target Milestone:** December 22 Capstone Presentation (Capgemini Insights & Data · Project 03)  
**Service Role:** Agent Orchestrator Service (default port **`8001`**)  
**Target Generated Stack:** Vue.js 3 (Vite + TypeScript) + FastAPI (Pydantic v2) + PostgreSQL *(confirmed team deviation from the PDF's React target)*  
**Last Verified Against Repo:** December 20, 2026

> **Purpose of this document:** Provide a single, accurate reference describing what the current agents actually do, how the orchestration architecture works end-to-end, what has already been addressed, what remains open inside this repository, and what depends on other teammates or external services.

---

## 1. High-Level Architecture

```
                         ┌──────────────────────────────────────────┐
                         │  IDE / Browser Client                    │
                         │  (Built-in Studio UI or Team Monaco IDE) │
                         └────────────────────┬─────────────────────┘
                                              │ REST + SSE (X-API-Key)
                                              ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                 AGENT ORCHESTRATOR SERVICE  (Port 8001)                        │
│                 FastAPI + LangGraph + Hybrid LLM Router                        │
│                                                                                │
│  [01 Supervisor] ──► [02 Architecture] ──► [HITL Gate 1: Plan Approval]        │
│                                                   │ (revise loop supported)    │
│                                                   ▼                            │
│  [04 Testing] ◄─── [03 Code Generation (Batched + Per-Batch Checkpoints)]      │
│       │                                           ▲                            │
│       ├── fail (repair < 2) ─► [05 Debugging] ────┤ (revise at Gate 2)         │
│       ├── fail (repair = 2) ─► [Stop Failed]      │                            │
│       └── pass ──────────────► [06 Code Quality]  │                            │
│                                    │              │                            │
│                                    ├─ blocking ───┼─► [05 Debugging]           │
│                                    └─ clean ──────► [HITL Gate 2: Review]      │
│                                                          │                     │
│                                            approved ─────┴─► ZIP Export        │
│                                            (locked to source_hash)             │
│                                                                                │
│  ┌───────────────────────┐  ┌────────────────────────┐  ┌───────────────────┐  │
│  │ Hybrid LLM Router     │  │ Policy & Compliance    │  │ Redacted Tracer   │  │
│  │ • Ollama (localhost)  │  │ • Compulsory WCAG 2.1  │  │ • SHA-256 proj ID │  │
│  │ • Gemini Free Tier    │  │ • DPDP Act 2023 (IN)   │  │ • Secrets stripped│  │
│  │ • 429 backoff/fallback│  │ • EU GDPR              │  │ • Local spans now │  │
│  └───────────────────────┘  └────────────────────────┘  └───────────────────┘  │
└──────┬─────────────────────────────┬────────────────────────────────┬──────────┘
       │ PersistenceAdapter          │ BuildProvider                  │ Local Stores
       │ (local | remote fail-loud)  │ (static | http | daytona)      │ (standalone)
       ▼                             ▼                                ▼
┌──────────────────┐       ┌─────────────────────┐         ┌─────────────────────┐
│ Workspace Svc    │       │ Build / Preview Svc │         │ ./state/ (SQLite)   │
│ Port 8000        │       │ Port 8002 (proposed)│         │ • orchestrator.db   │
│ (PostgreSQL)     │       │ or Daytona module   │         │ • checkpoints.sqlite│
│ [TEAM OWNED]     │       │ [TEAM / PENDING]    │         │ ./checkpoints/*.json│
└──────────────────┘       └─────────────────────┘         └─────────────────────┘
```

### Multi-Service Port Layout
| Service | Local Host URL | Docker Service Name | Current Status |
|---|---|---|---|
| **Workspace Service** (PostgreSQL) | `http://localhost:8000` | `http://workspace:8000` | Built separately by team |
| **Agent Orchestrator** *(this repo)* | `http://localhost:8001` | `http://orchestrator:8001` | Ready for standalone runs; adapter boundary implemented |
| **Build / Preview Service** | `http://localhost:8002` | `http://build:8002` | Proposed; not finalized (`static` mode active today) |

---

## 2. What Each Agent Currently Does

Every agent uses a strict **CO-STAR** prompt (`Context`, `Objective`, `Style`, `Tone`, `Audience`, `Response`) in `app/prompts.py`, receives the active **compulsory WCAG 2.1 AA + regional DPDP/GDPR compliance pack**, and returns schema-validated JSON via Pydantic v2.

| # | Agent / Node | Current Model / Provider | Inputs | Outputs | Key Guardrails & Notes | Tracing Hook |
|---|---|---|---|---|---|---|
| 01 | **Supervisor** (`supervisor`) | Local Ollama (`qwen2.5-coder:7b`) | User prompt + compliance block | `SupervisorOutput` (`summary`, `clarifying_questions`) | Never sees raw generated code; scopes rich multi-view workflows, CRUD, search/filter/sort, and compliance goals. | Not wired yet |
| 02 | **Architecture** (`architect`) | Local Ollama (`qwen2.5-coder:7b`) | Prompt, supervisor summary, compliance rules, optional `previous_plan` + `plan_feedback` | `ArchitectureContract` (entities, `/api/v1/...` routes, pages, acceptance checks, `clarifying_questions`, 3 logical `batches`) | Enforces regex contracts (PascalCase entities, snake_case fields, valid HTTP methods/paths); handles Gate 1 revision loops. | Not wired yet |
| — | **Gate 1: Plan Approval** (`plan_approval`) | Human-in-the-loop (LangGraph `interrupt`) | Proposed `ArchitectureContract` | `{ approved, revise, feedback, edited_plan? }` | Supports iterative plan revision before spending coding quota; emits waiting event once (no duplicate on resume). | N/A |
| 03 | **Code Generation** (`generator`) | Gemini API (`gemini-helium` → `gemini-3.5-flash-lite` → Ollama fallback) | Contract, **1 batch at a time**, compact `existing_files_summary`, compliance rules, optional `review_feedback` | `BatchFileBundle` (`{ summary, files[] }`) | Generates 3 logical batches (`batch_1_backend`, `batch_2_frontend_core`, `batch_3_frontend_ui`); saves each batch atomically to `./checkpoints/<run_id>.json`; guarantees `frontend/preview.html` exists; normalizes `./` paths and validates manifests. | Not wired yet |
| 04 | **Testing** (`tester`) | `BuildProvider` (`static` today) + Local Ollama (`qwen2.5-coder:7b`) | Accumulated candidate files, acceptance checks, compliance profile | `verification` report + `source_hash` + `build_id` + `TestAgentOutput` (`manual_checks`) | Runs deterministic zero-quota static checks first (never executes untrusted code). Emits exact failing check names before routing to Debugging. | **Wired** |
| 05 | **Debugging** (`debugger`) | Retry 1: Local Ollama; **Retry 2: Gemini escalation** | **Only failing file(s)**, failed check details, blocking quality findings, compliance rules | `BatchFileBundle` (changed files only) | **Hard max 2 repairs per run** (`MAX_REPAIRS=2`). **Protects `backend/tests/test_api.py`** (cannot edit tests to hide failures unless `python_syntax` fails on that test file). | **Wired** |
| 06 | **Code Quality** (`quality`) | Local Ollama (`qwen2.5-coder:7b`) | Contract, compliance rules, **compact file excerpts** (2,400 chars/file), static verification report | `QualityReview` (max 3 findings with `severity`, `path`, `line`, `finding`) | Zero Gemini quota. Only `blocking` findings trigger repair (within the 2-repair budget). Rejects findings referencing non-existent file paths. | Not wired yet |
| — | **Gate 2: Candidate Review** (`candidate_review`) | Human-in-the-loop (LangGraph `interrupt`) | File list, verification report, quality review, live preview | `{ approved, request_changes, feedback }` | Locks `approved_source_hash` (SHA-256) on approval; clears it on revision/rejection. `export_eligible` stays `false` until a real runtime build passes. | N/A |
| — | **Stop Failed** (`stop_failed`) | Orchestrator control node | Exceeded repair budget | `status="failed"`, `error_category="verification_failed"` | Controlled stop with clear event log; candidate is never approved or exported. | N/A |

### Offline Template Mode
When `USE_TEMPLATE_PREVIEW=true` (or during unit tests), `LocalPreviewModel` replaces Ollama/Gemini with deterministic built-in Vue 3 + FastAPI + `preview.html` templates from `app/preview_templates.py`. This keeps UI demos and tests fast without burning API quota.

---

## 3. Hybrid LLM Router (`app/llm_router.py`)

| Feature | Current Behavior |
|---|---|
| **Local Ollama connection** | Direct `http://localhost:11434` (Docker: `http://ollama:11434`). **No ngrok/tunnel headers.** Sends `keep_alive` (`10m` default) so `qwen2.5-coder:7b` stays warm on the GPU. |
| **Gemini endpoint & auth** | Calls `generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key` header (never query string). Omits deprecated `temperature`/`top_p` fields on Gemini 4/3 aliases. |
| **Proactive cooldown gate** | `asyncio.Lock` enforcing `GEMINI_MIN_GAP_SEC` (default `13s`) between consecutive Gemini calls to stay within free-tier RPM limits. |
| **Smart `429` & error recovery** | Detects HTTP `429`, `RESOURCE_EXHAUSTED`, and transient `500/502/503/504`/timeouts. Parses `retryDelay` / `Retry-After` if present; otherwise applies exponential backoff + jitter (capped at `90s`). |
| **Daily quota (`RPD`) fast-fail** | Detects `PerDay` / `RequestsPerDay` errors and skips futile retries immediately to move down the fallback chain. |
| **Fallback chain** | `GEMINI_CODING_MODEL` (`gemini-helium`) → after 2 retries → `GEMINI_FALLBACK_MODEL` (`gemini-3.5-flash-lite`) → final graceful fallback to local Ollama. |
| **JSON repair** | Strips markdown fences and retries once with the validation error message if JSON fails strict Pydantic parsing. |
| **Live status events** | Emits `[RATE_LIMIT]`, `[BACKOFF]`, `[FALLBACK]`, and `[RESUMED]` events directly into console logs and the SSE Activity stream. |
| **Local `429` simulation hook** | Controlled by commented env var `SIMULATE_GEMINI_429` in `.env.example` for testing recovery without spending quota. |

> **Important Note on Model Topology:** Earlier you mentioned *"Gemini supervisor, Qwen agents"*. In the **actual implemented code**, per the hybrid cost-saving architecture, **Ollama (`qwen2.5-coder:7b`) runs Supervisor, Architect, Tester, Debugger retry #1, and Quality**, while **Gemini runs batched Codegen and Debugger retry #2**. Confirm with your team if you want to keep this split (recommended for free-tier quota efficiency) or move Supervisor to Gemini.

---

## 4. Compulsory Accessibility & Regional Privacy Compliance

Defined in `app/compliance.py`, injected into **every** agent prompt, and statically verified in `app/verification.py`:

- **WCAG 2.1 AA Accessibility (COMPULSORY — not a dropdown option):**
  - The UI dropdown in `public/index.html` now controls **Privacy jurisdiction only** (`Auto-detect`, `India (DPDP Act 2023)`, `Europe (GDPR)`, `India + Europe`, `Global (Standard privacy baseline)`).
  - Every generated app must include `<html lang="en">`, skip link (`#main-content`), semantic `<header>`/`<main>`/`<footer>`, explicit `<label for="...">`, `aria-live="polite"`, `role="dialog" aria-modal="true"`, `:focus-visible` outlines, and `@media (prefers-reduced-motion: reduce)`.
- **DPDP Act 2023 (India):** Privacy Notice modal (purpose, retention, DPBI complaint path, regional language readiness), **unchecked** affirmative consent checkbox, one-click Withdraw Consent, Grievance Officer contact/redressal, Data Principal rights (summary/edit/erase/nominee), under-18 parental consent note.
- **EU GDPR:** Cookie consent banner with **equal visual weight** for `Accept All`, `Reject All`, and `Manage Preferences` (non-essential off by default), persistent footer withdrawal control, Transparency Privacy Notice (lawful basis, recipients, transfer note, retention), DPO contact, Data Subject rights (JSON export, rectify, erase, object/restrict, 30-day SLA).
- **Auto-repair:** Missing controls fail `accessibility_wcag_aa` or `privacy_compliance:<region>` and automatically trigger Debugging within the 2-repair budget.

---

## 5. Persistence, Checkpointing & Selective Context Retrieval

### Current Local Stores (Standalone Mode — `PERSISTENCE_MODE=local`)
1. **`./state/orchestrator.sqlite3` (`RunStore`):** WAL-mode SQLite storing `runs`, `idempotency` (`(project_id, idempotency_key) -> request_hash, run_id`), and sequenced `events` for SSE reconnection (`?after=<seq>`).
2. **`./state/checkpoints.sqlite` (`AsyncSqliteSaver`):** LangGraph graph state keyed by `thread_id = run_id` for interrupt/resume at Gates 1 and 2.
3. **`./checkpoints/<run_id>.json` (`BatchCheckpointStore`):** Atomic temp-file-and-rename JSON written after each completed Codegen/Debugger batch so interrupted runs skip completed batches on `POST /v1/runs/{run_id}/resume`.

### Adapter Boundaries Added (`app/adapters/`)
- **`PersistenceAdapter` (`app/adapters/persistence.py`):**
  - `LocalPersistenceAdapter` wraps existing SQLite + JSON checkpoint stores.
  - `RemoteWorkspaceClient` targets `WORKSPACE_SERVICE_URL` (`:8000` host / `http://workspace:8000` Docker) with `X-Internal-Service-Key` auth, explicit connect/read timeouts, typed Pydantic DTOs, and HTTP `409 Conflict` handling. **Strict fail-loud policy: NEVER silently falls back to local snapshots when `PERSISTENCE_MODE=remote`.**
- **`BuildProvider` (`app/adapters/build_provider.py`):**
  - `StaticBuildProvider` wraps `app/verification.py` (default today).
  - `HttpBuildServiceClient` targets `BUILD_SERVICE_URL` (`:8002` host / `http://build:8002` Docker).
  - `DaytonaBuildProvider` placeholder reserved until the team's Daytona code is reviewed and mounted.
- **`RedactedTracer` (`app/adapters/tracing.py`):**
  - Records bounded sanitized spans (`project_id_hash` via SHA-256, `run_id`, `revision`, `node`, `duration_ms`, `model`, `build_id`, `repair_count`, `error_category`). Strips API keys, emails, and local paths.

### How Follow-Up Edits Avoid Loading the Whole Codebase
Instead of pulling an entire PostgreSQL repository into the LLM prompt:
1. Fetch **manifest only** (`GET` metadata: `path`, `content_hash`, `size_bytes`, `summary`, `symbols`, `active_file`).
2. `Supervisor` classifies intent (`explain` read-only vs. `targeted_edit` vs. `new_app`).
3. `Architecture` outputs an **impact map** listing only the 2–5 affected files (+ migration plan).
4. Fetch **only those affected files** (or active snippet for `F07` explain).
5. Return **`HunkPatchBundle`** unambiguous search-and-replace hunks (`app/schemas.py` → `apply_hunk_patches`), leaving unrelated files and manual edits untouched.

---

## 6. Security, Static Verification & Reliability Controls

- **Path & manifest allowlists (`app/policy.py`):**
  - Authorized roots: `frontend/`, `backend/`, `tests/`, and `README.md`.
  - Blocks traversal, `.env*`, `.npmrc`, `.pypirc`, `.netrc`, keys/certs.
  - Approved npm packages: `vue`, `vue-router`, `vite`, `@vitejs/plugin-vue`, `typescript`, `vue-tsc` (registry semver only; safe single commands only—no `&&`, `postinstall`, `curl`, `wget`).
  - Approved Python packages: `fastapi`, `python-multipart`, `uvicorn`, `pydantic`, `sqlalchemy`, `alembic`, `psycopg`, `pytest`, `httpx` (no pip CLI flags or URLs).
  - Stack filter avoids false positives on English phrases (`"next page"`, `"express interest"`, `"node graph editor"`, `"Phoenix hotel"`).
- **Static verification checks (`app/verification.py`):**
  `authorized_paths`, `required_files` (accepting `.js` or `.ts` Vite/main entries), `dependencies:*`, `preview_safety` (blocks external scripts/links/network calls/CSP overrides), `preview_quality` (rejects bare `<div id="app"></div>` or `"Loading..."`), `accessibility_wcag_aa`, `privacy_compliance:<region>`, `python_syntax` (`ast.parse`), `vue_sfc_syntax` (balanced tags), `fastapi_contract` (`CORSMiddleware`, routes, `/healthz`, Pydantic v2), `frontend_secret_safety` (blocks `GEMINI_API_KEY` / Gemini URLs in `frontend/`), `vue_target`.
- **Sandboxed live preview:** `<iframe sandbox="allow-scripts">` (no `allow-same-origin`) with strict host-injected CSP.
- **Export integrity:** `GET /v1/runs/{run_id}/export.zip` returns `409` unless `status == "approved"` **and** the current computed SHA-256 `source_hash` matches `approved_source_hash` (exposed via `X-Source-Hash`).
- **Active-execution timeout fix:** `app/main.py` now enforces `MAX_RUN_DURATION_SECONDS=1800` per active invocation rather than counting Gate 1/2 human review wait time from `run["created_at"]`. On timeout/failure, `public/app.js` resets stuck `Working`/`Waiting` badges to `Failed`/`Cancelled`.

---

## 7. Official Problem Statement Coverage Matrix

| Area / Requirement | Status | Notes |
|---|---|---|
| Six LangGraph agents + 2 HITL gates | **Done** | Implemented in `app/graph.py` |
| Bounded repair loop (max 2 attempts) | **Done** | Hard-capped at `2` in `app/settings.py` |
| Test-suite immutability during repair | **Done** | Protects `backend/tests/test_api.py` unless syntax broken |
| Idempotent `POST /v1/runs` + sequenced SSE | **Done** | `RunStore` SQLite WAL + `?after=<seq>` |
| Batched generation + crash/resume checkpoints | **Done** | `./checkpoints/<run_id>.json` + `/resume` |
| Hybrid local Ollama + Gemini `429` resilience | **Done** | `app/llm_router.py` |
| Compulsory WCAG 2.1 AA + DPDP/GDPR packs | **Done** | Unconditional WCAG + regional privacy packs + UI fixed |
| Approval bound to `source_hash` + gated ZIP | **Done** | Verified on `export.zip` with `X-Source-Hash` |
| Explicit `local` vs. fail-loud `remote` adapter | **Done (interface)** | `app/adapters/persistence.py` (awaiting finalized `:8000` API) |
| `BuildProvider` abstraction + Daytona slot | **Done (interface)** | `app/adapters/build_provider.py` (Daytona code missing) |
| Search-and-replace hunk patch helper | **Done (helper)** | `HunkPatchBundle` + `apply_hunk_patches` in `app/schemas.py` |
| Redacted tracing (`project_id_hash`, secret stripping) | **Partial** | `tester` + `debugger` wired; live LangSmith export pending |
| Read-only explain (`F07`) & targeted edit (`F08`) graph routing | **Missing** | Adapters/hunks ready; graph nodes not wired yet |
| 5-task paired evaluation harness (15% marks) | **Missing** | `benchmark/tasks.json` exists; `benchmark/run_eval.py` not built |
| Isolated Docker/Daytona build + live DB tests (`F05`, `F10`) | **Team / Pending** | Static-only today (`runtime_build: "not_run"`) |
| Workspace PostgreSQL CRUD, RBAC, Monaco IDE (`F01`, `F06`, `F11`) | **Team Owned** | Separate Workspace Service (`:8000`) & IDE |

---

## 8. What Is Still Missing Inside This Repo (AI Orchestration Backlog)

1. **Wire `_trace(...)` into the remaining 4 agents** (`supervisor`, `architect`, `generator`, `quality`) in `app/graph.py`.
2. **Add live LangSmith HTTP export** in `RedactedTracer` (gated by `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY`, with graceful fallback when offline).
3. **Wire selective context & patch-only flows in `app/graph.py`:**
   - Read-only `explain` branch (`F07`: fetches active file only, zero patch/build).
   - Targeted edit branch (`F08`: manifest → impact map → selective file read → `HunkPatchBundle`).
4. **Add `benchmark/run_eval.py`:** Execute the 5 frozen tasks in `benchmark/tasks.json`, comparing initial candidate vs. post-repair candidate (0–2 repairs) and writing reproducible JSON/Markdown evidence (**15% of final rubric**).
5. **Update legacy port references** in older guides (`docs/END_TO_END_PLAYBOOK.md`, `docs/COMPLETE_LOCAL_GUIDE.md`, `docs/WORKFLOW_WALKTHROUGH.md`, `docs/LIVE_PREVIEW_ARCHITECTURE.md`) from `8000` to `8001`.
6. **Optional hardening:** Notice `app/main.py` currently recovers runs using LangGraph SQLite + local JSON checkpoints; once `PERSISTENCE_MODE=remote` is enabled, wire `save_candidate_snapshot()` and `commit_revision()` directly into `quality` / `candidate_review`.

---

## 9. What Relies on Your Team / External Inputs

1. **Workspace Service (`:8000`) finalized API contract** — confirm exact endpoint paths, auth header name (`X-Internal-Service-Key` vs. Bearer), manifest JSON shape, and HTTP `409 Conflict` behavior against `docs/SERVICE_INTEGRATION_CONTRACT.md`.
2. **Actual Daytona implementation** — Daytona does **not** exist in this repository today. Share the existing Daytona module/repo so we can wrap it cleanly in `DaytonaBuildProvider`.
3. **Build / Preview Service (`:8002`) decision** — confirm whether isolated Docker builds + disposable PostgreSQL + pytest execution will run inside a separate `:8002` service or inside `DaytonaBuildProvider`.
4. **Model assignment confirmation** — confirm keeping **Ollama for Supervisor/Architect/Tester/Debugger-1/Quality + Gemini for batched Codegen/Debugger-2** (recommended), or switching Supervisor to Gemini.
5. **Evaluator sign-off on Vue 3** — record written confirmation that Vue 3 is approved in place of the PDF's React target stack.
6. **Local environment verification** — run `pytest`, a live Ollama + Gemini generation, a simulated `429` test (`SIMULATE_GEMINI_429=2`), and an end-to-end exported-ZIP run with PostgreSQL on your local machine (this sandbox container does not have `pydantic`, `fastapi`, `langgraph`, `httpx`, or `pytest` installed).

---

## 10. Current Agent Service API Reference (`:8001`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/healthz` | Unauthenticated liveness check (`service`, `port`, `persistence_mode`, `build_provider`, `model_mode`, `gemini_configured`) |
| `GET` | `/v1/integration/health` | Probes configured `PersistenceAdapter` and `BuildProvider` |
| `GET` | `/v1/meta` | Stack info, agent prompts, allowlists, compliance packs, repair cap |
| `GET` | `/v1/benchmark/tasks` | Returns frozen tasks from `benchmark/tasks.json` |
| `GET` | `/v1/docs` | Serves registered markdown guides |
| `GET` | `/v1/runs` | Latest 20 run summaries |
| `POST` | `/v1/runs` | Starts run (`Idempotency-Key` header required; `202` accepted, `422` unsupported stack, `409` idempotency conflict) |
| `GET` | `/v1/runs/{run_id}` | Full run state, plan, candidate, verification, quality review |
| `GET` | `/v1/runs/{run_id}/events?after=<seq>` | Sequenced SSE progress stream including `[RATE_LIMIT]`, `[BACKOFF]`, `[FALLBACK]`, `[RESUMED]` |
| `POST` | `/v1/runs/{run_id}/plan-approval` | Gate 1: approve, edit, revise, or reject plan |
| `POST` | `/v1/runs/{run_id}/review` | Gate 2: approve (locks `source_hash`), request changes, or reject |
| `POST` | `/v1/runs/{run_id}/cancel` | Cancels active run |
| `GET` | `/v1/runs/{run_id}/checkpoint` | Inspects completed batches and saved files metadata |
| `POST` | `/v1/runs/{run_id}/resume` | Resumes run skipping completed batches |
| `GET` | `/v1/runs/{run_id}/traces` | Returns redacted LangSmith-compatible trace spans |
| `GET` | `/v1/runs/{run_id}/export.zip` | Downloads approved ZIP (`409` unless approved and `source_hash` matches) |

---

## 11. Suggested Action Order Before December 22

1. **Share this document + `docs/SERVICE_INTEGRATION_CONTRACT.md`** with your Workspace and Build/Daytona teammates to lock the `:8000` API shape and retrieve the Daytona code.
2. **Finish the internal orchestration items** (Section 8: trace remaining 4 nodes, live LangSmith export, `F07`/`F08` selective-context graph routing, `benchmark/run_eval.py`, doc port sync).
3. **Wire `PERSISTENCE_MODE=remote` and `DaytonaBuildProvider`** once teammates finalize their contracts.
4. **Run the local verification pass** (`pytest` + live Ollama/Gemini + 5-task evaluation report + clean-machine exported ZIP test) for the presentation evidence pack.
