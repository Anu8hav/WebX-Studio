# Service Integration Contract (Proposed Capabilities — For Team Alignment)

> **Status:** Proposal for cross-team review before the December 22 presentation.  
> Exact endpoint paths and auth header names on the **Workspace Service (`:8000`)** and proposed **Build/Preview Service (`:8002`)** are **not finalized** until confirmed with the owning teammates.

---

## 1. Service Topology & Ports

| Service | Host Dev URL | Docker Service URL | Owner | Responsibility |
|---|---|---|---|---|
| **Workspace Service** | `http://localhost:8000` | `http://workspace:8000` | Workspace Team | Authoritative PostgreSQL store for projects, immutable revisions, file blobs, manual edits, roles, approvals, and exports. |
| **Agent Orchestrator** *(this repo)* | `http://localhost:8001` | `http://orchestrator:8001` | AI Orchestration | 6-agent LangGraph workflow, hybrid Ollama + Gemini router, selective context assembly, compulsory WCAG 2.1 AA + regional DPDP/GDPR enforcement, max 2 repairs, redacted tracing. |
| **Build / Preview Service** *(proposed)* | `http://localhost:8002` | `http://build:8002` | Platform / Sandbox Team | Isolated container builds, disposable PostgreSQL migrations, pytest execution, short-lived preview URLs, cleanup. |

**Generated Target Stack:** Vue.js 3 (Vite + TypeScript) + FastAPI (Pydantic v2) + PostgreSQL.

---

## 2. Internal Authentication & Error Handling

- Every internal service-to-service call from the Agent Service sends:
  - `X-Internal-Service-Key: <INTERNAL_SERVICE_TOKEN>` (when configured)
  - `Accept: application/json` / `Content-Type: application/json`
- Explicit timeouts (`HTTP_CONNECT_TIMEOUT_SECONDS=5`, `HTTP_READ_TIMEOUT_SECONDS=30`; Build calls >= 60s).
- **Strict Fail-Loud Policy:** When `PERSISTENCE_MODE=remote`, any timeout, HTTP 5xx, auth failure, or unreachable Workspace Service raises `PersistenceError` and fails the run visibly. **It never silently falls back to local SQLite or local snapshots.**
- **Optimistic Concurrency:** Any revision-mutating operation must check `expected_revision` and return **HTTP 409 Conflict** when stale.

---

## 3. Required Capabilities from Workspace Service (`:8000`)

These capabilities avoid loading the entire codebase into LLM context during follow-up edits (**F06–F09**):

1. **Fetch Project File Manifest (Metadata Only)**
   - **Provisional call:** `GET /projects/{project_id}/files?revision_id=<rev>&metadata_only=true&active_file=<path>`
   - **Required response:**
     ```json
     {
       "project_id": "proj-1",
       "revision_id": "rev-42",
       "source_hash": "<sha256>",
       "active_file": "frontend/src/App.vue",
       "files": [
         {
           "path": "backend/app/main.py",
           "content_hash": "<sha256>",
           "size_bytes": 4120,
           "language": "python",
           "summary": "FastAPI CRUD routes and CORS setup",
           "symbols": ["@app.get('/api/v1/items')"]
         }
       ]
     }
     ```
2. **Fetch Selected File Contents (Only Affected Files)**
   - **Provisional call:** `POST /projects/{project_id}/files/batch`
   - **Request:** `{ "revision_id": "rev-42", "paths": ["backend/app/schemas.py", "backend/app/main.py"] }`
   - **Response:** `{ "files": [{ "path": "...", "content": "...", "content_hash": "<sha256>" }] }`
3. **Save Candidate Snapshot (Does NOT Move Active Revision Pointer)**
   - **Provisional call:** `POST /projects/{project_id}/candidates`
   - **Request:** `{ project_id, base_revision, run_id, source_hash, files[], verification_summary, quality_summary, compliance_profile }`
   - **Response:** `{ "candidate_id": "cand-99" }`
4. **Commit Accepted Revision (With Optimistic Lock)**
   - **Provisional call:** `PATCH /projects/{project_id}/files`
   - **Request:** `{ project_id, expected_revision, candidate_id, run_id, source_hash, approved_by }`
   - **Response:** `200` `{ project_id, revision_id, source_hash, committed: true }` OR **`409 Conflict`** if `expected_revision` is stale.
5. **Health Probe**
   - **Call:** `GET /healthz` -> `{ "status": "ok" }`

*(Tip for PostgreSQL schema: separate `file_blobs(content_hash, content)` from `revision_files(revision_id, path, content_hash, summary, symbols_json)` so unchanged files deduplicate cleanly across revisions and diffs/restores are instant.)*

---

## 4. Proposed Capabilities from Build/Preview Service (`:8002`)

Used only when `BUILD_PROVIDER=http`. Until finalized, `BUILD_PROVIDER=static` wraps `app/verification.py`.

1. **Verify & Build Immutable Snapshot**
   - **Provisional call:** `POST /builds`
   - **Request:** `{ project_id, run_id, revision_id, source_hash, files[], acceptance_checks[], compliance_profile, test_profile }`
   - **Response:** `{ build_id, provider, passed, profile, runtime_build, database_persistence, migration_status, health_status, preview_url, checks[], diagnostics[], warning }`
2. **Health Probe**
   - **Call:** `GET /healthz` -> `{ "status": "ok" }`

**Daytona Note:** No Daytona SDK or runner code exists inside this repository. `app/adapters/build_provider.py` reserves `DaytonaBuildProvider` so the team's existing Daytona module can be wrapped here once reviewed—without changing any LangGraph node.

---

## 5. Agent Service Endpoints Exposed to IDE / Team (`:8001`)

- `GET /healthz` — Unauthenticated liveness check (reports `service`, `port`, `persistence_mode`, `build_provider`, `model_mode`, `gemini_configured`).
- `GET /v1/integration/health` — Probes active `PersistenceAdapter` and `BuildProvider` (fail-loud diagnostics).
- `GET /v1/runs/{run_id}/traces` — Redacted LangSmith-compatible spans (`project_id_hash`, `node`, `duration_ms`, `model`, `build_id`, `repair_count`, `error_category`; zero prompts, source code, secrets, or local paths).
- `GET /v1/runs/{run_id}/checkpoint` & `POST /v1/runs/{run_id}/resume` — Per-batch checkpoint inspection and resume.
- `GET /v1/runs/{run_id}/export.zip` — Strictly gated on `status == "approved"` **and** matching `approved_source_hash` (`X-Source-Hash` response header).
- All existing `/v1/meta`, `/v1/runs`, `/v1/runs/{run_id}/events` (SSE), `/plan-approval`, `/review`, `/cancel`, `/v1/benchmark/tasks`, and `/v1/docs` endpoints remain preserved.

---

## 6. Key Environment Variables

| Variable | Standalone Default | Docker Integrated Example |
|---|---|---|
| `APP_PORT` | `8001` | `8001` |
| `PERSISTENCE_MODE` | `local` | `remote` |
| `WORKSPACE_SERVICE_URL` | `http://localhost:8000` | `http://workspace:8000` |
| `BUILD_PROVIDER` | `static` | `http` or `daytona` |
| `BUILD_SERVICE_URL` | `http://localhost:8002` | `http://build:8002` |
| `INTERNAL_SERVICE_TOKEN` | *(empty)* | `<shared-secret>` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | `http://ollama:11434` |
| `LOCAL_MODEL` | `qwen2.5-coder:7b` | `qwen2.5-coder:7b` |
| `GEMINI_CODING_MODEL` | `gemini-helium` | `gemini-helium` |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | `gemini-3.5-flash-lite` |
| `MAX_REPAIRS` | `2` *(hard cap: 2)* | `2` |
| `MAX_RUN_DURATION_SECONDS` | `1800` *(active per-turn)* | `1800` |
| `LANGSMITH_TRACING` | `false` | `true` *(with `LANGSMITH_API_KEY`)* |
