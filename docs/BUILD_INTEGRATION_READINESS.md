# Build Service integration readiness

Scope: `backend/build-service/**` only. AI_Web was read at secured commit
`9bfc6559aba676d1a1940f55a3f4be61dc662f41` with `git show`/`git grep`; its
working tree was not touched. Baseline: `fa938146a470a8635d0b88e7cea3e409733ef3c4`.

## Verified HTTP endpoints

Base URL: `BUILD_SERVICE_URL` (default `http://localhost:8002`). All paths
below were confirmed in `app/main.py` and the generated OpenAPI document.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | public | `{"status":"ok","service":"build-service"}` |
| GET | `/ready` | public | `{"status":"ok","service":"build-service"}` |
| POST | `/builds` | `X-Internal-Service-Key` | Verify/build a candidate in Daytona; returns `BuildResult` |
| POST | `/preview/start` | `X-Internal-Service-Key` | Create or reattach a preview sandbox |
| GET | `/preview/status` | `X-Internal-Service-Key` | Preview session metadata by `run_id` |
| GET | `/preview/url` | `X-Internal-Service-Key` | Signed preview URL by `run_id` |
| POST | `/preview/stop` | `X-Internal-Service-Key` | Delete the preview sandbox |

OpenAPI lists `/health`, `/ready`, `/builds`, and the four preview paths.
`/builds` parses the body via raw `Request`, so OpenAPI documents the
`BuildResult` response but not the `BuildRequest` body or the API-key header;
runtime auth is enforced by a FastAPI dependency. The authoritative request
schema is `app/models.py::BuildRequest`.

## Request and response examples

`POST /builds` request (identical field set to AI_Web `BuildRequest`):

```json
{
  "project_id": "project-1",
  "run_id": "run-1",
  "revision_id": "local",
  "source_hash": "<sha256 computed over files>",
  "files": [
    {"path": "frontend/src/App.vue", "content": "<template><main>ok</main></template>"},
    {"path": "backend/requirements.txt", "content": "fastapi>=0.115\n"}
  ],
  "acceptance_checks": ["renders candidate"],
  "compliance_profile": {"label": "strict"},
  "test_profile": "http"
}
```

Success response (HTTP 200; field set identical to AI_Web `BuildResult`):

```json
{
  "build_id": "daytona-0123456789ab",
  "provider": "daytona",
  "passed": true,
  "profile": "daytona_frontend_build",
  "runtime_build": "passed",
  "database_persistence": "not_run",
  "migration_status": "not_run",
  "health_status": "not_run",
  "preview_url": null,
  "checks": [
    {"name": "runtime_policy", "passed": true, "detail": "Candidate paths and dependency manifests validated."},
    {"name": "frontend_build", "passed": true, "detail": "..."}
  ],
  "diagnostics": [],
  "warning": ""
}
```

Policy/verification failure is still HTTP 200 with `passed: false`; the reason
is in `warning` (for example `policy_failure`, `install_failure`,
`build_failure`, `test_failure`, `infrastructure_failure`) and in
`diagnostics` (`severity`, `path`, `line`, `message`). HTTP errors are: 401
missing/wrong key, 503 key not configured, 413 `Content-Length` over
`MAX_REQUEST_BYTES`, 422 invalid JSON/schema, 500 unexpected error. AI_Web's
`HttpBuildServiceClient` raises `BuildProviderError` on any status >= 400.

Preview examples:

```json
// POST /preview/start
{"run_id": "run-1", "files": [{"path": "frontend/src/App.vue", "content": "..."}], "sandbox_id": null}
// -> {"status": "running", "sandbox_id": "sbx-1", "port": 5173, "expires_at": "..."}

// GET /preview/status?run_id=run-1
// -> metadata above, or {"status": "not_started"}

// GET /preview/url?run_id=run-1
// -> {"preview_url": "https://..."} or HTTP 404

// POST /preview/stop
{"run_id": "run-1"}
// -> {"status": "stopped", "run_id": "run-1"}
```

Signed URLs are generated on demand and never stored. `expires_at` is a
session lifetime; expired sessions are deleted on the next
`start`/`status`/`url` call.

## Required environment variables

Build Service (`backend/build-service/.env.example`):

| Variable | Default | Integration role |
|---|---|---|
| `APP_ENV` | `development` | `production` requires `BUILD_SERVICE_INTERNAL_KEY` at startup |
| `APP_HOST` / `APP_PORT` | `127.0.0.1` / `8002` | Bind address |
| `BUILD_SERVICE_INTERNAL_KEY` | empty | Required for all protected endpoints; must equal AI_Web `INTERNAL_SERVICE_TOKEN` |
| `MAX_REQUEST_BYTES` | `1048576` | `/builds` body cap from `Content-Length` |
| `MAX_BUILD_FILES` / `MAX_FILE_BYTES` | `200` / `1048576` | Candidate limits |
| `BUILD_TIMEOUT_SECONDS` | `600` | Configured build budget; see blocker 3 |
| `MAX_CONCURRENT_BUILDS` | `4` | Build semaphore |
| `PREVIEW_TTL_SECONDS` / `PREVIEW_PORT` / `BACKEND_PORT` | `3600` / `5173` / `8000` | Preview lifecycle |
| `SITE_STUDIO_STATE_DIR` | `./state` | Local state path (not used for candidate persistence) |
| `DAYTONA_API_KEY` | empty | Daytona credential, read only when a sandbox is used; never logged or returned |

AI_Web (`app/settings.py` at the secured commit): `BUILD_PROVIDER=http`,
`BUILD_SERVICE_URL=http://127.0.0.1:8002`, `INTERNAL_SERVICE_TOKEN=<same
secret>`, `HTTP_CONNECT_TIMEOUT_SECONDS=5`, and a read timeout large enough for
a full build (see blocker 1).

## Service authentication

- Build Service expects header `X-Internal-Service-Key` with value
  `BUILD_SERVICE_INTERNAL_KEY` (`hmac.compare_digest`, constant time).
- AI_Web `HttpBuildServiceClient._headers()` sends `X-Internal-Service-Key:
  <INTERNAL_SERVICE_TOKEN>` and includes the header on `/health` too (health
  ignores it).
- No key configured: protected endpoints return 503; `APP_ENV=production`
  refuses to start. Missing/wrong key: 401. Health/readiness stay public.
- The key is never logged, never returned in a response, and never uploaded to
  a sandbox.

## Candidate verification workflow

1. AI_Web `tester` computes `compute_source_hash(candidate)` and posts the
   uncommitted candidate with `revision_id = state["base_revision"]` (commonly
   `local`) and `test_profile = active_build_provider.mode`.
2. Build Service validates `files` (non-empty, paths under `frontend/`,
   `backend/`, `tests/` or allowed root files, no duplicates/traversal, size
   limits) and re-computes the source hash. Mismatch or policy failure returns
   a failed `BuildResult` before any sandbox is created.
3. Verification runs only inside a disposable Daytona sandbox: npm install,
   `vite build`, pip install, backend import, pytest. `app/main.py` passes
   build IDs and checks back; `database_persistence` remains `not_run`.
4. Build Service does not read the Workspace database, does not commit a source
   revision, and does not implement approval. A candidate is verified as
   submitted, bound by `source_hash` and `run_id`; `revision_id` is metadata
   only. Repeated requests create independent sandboxes and build IDs.

`compute_source_hash` was verified against an independent implementation of
the AI_Web algorithm (sorted stripped paths, SHA-256 of UTF-8 content,
`json.dumps(..., ensure_ascii=True, separators=(",", ":"), sort_keys=True)`),
including non-ASCII content.

## Preview lifecycle

- `POST /preview/start`: reuses an active session for `run_id`; if `sandbox_id`
  is supplied it reattaches after probing ports; otherwise creates a sandbox,
  uploads files, installs Python/npm dependencies, starts the FastAPI backend
  with a disposable SQLite `DATABASE_URL=sqlite:///./site_studio_preview.db`,
  then starts Vite on port 5173. Startup failure deletes the sandbox.
- `GET /preview/url`: calls Daytona `create_signed_preview_url` at request time;
  URL is not persisted. Expired sessions return 404.
- `GET /preview/status`: active metadata or `not_started`.
- `POST /preview/stop` and expiry: delete the sandbox. Repeated stop is safe.
- Preview accepts only the fixed command-free `sandbox.json` profile
  (`vue-fastapi-preview`); no platform DSN or credentials are injected.
- `app/preview.py` now enforces `PREVIEW_TTL_SECONDS` using a monotonic expiry,
  so `/builds` and preview URLs cannot reuse a stale session.

## Timeout and retry behavior

- Build Service per-step Daytona timeouts: npm install 300 s, frontend build
  120 s, pip install 300 s, backend import 120 s, pytest 180 s;
  `DaytonaSandbox.execute_result` accepts only 1–600 s and converts Daytona
  command timeouts into classified failures (`infrastructure_failure` for
  install steps, `build_failure`/`test_failure` otherwise).
- Preview port probes allow 30 attempts at 1 s intervals; reattach probes once.
- No automatic retry inside Build Service. A retry is a new `/builds` request
  and a new sandbox. AI_Web's repair loop may call the provider again; preview
  `start` is idempotent per active `run_id`.
- AI_Web's current HTTP client uses `max(HTTP_READ_TIMEOUT_SECONDS, 60.0)`,
  i.e. 60 s by default. Real builds can exceed 1000 s, so the default
  integration will time out even though the server continues. See blocker 1.
- `BUILD_TIMEOUT_SECONDS` is parsed but not enforced as a global deadline;
  see blocker 3.

## Required AI_Web adapter changes

No DTO or endpoint-path changes are needed at the secured commit. These are
the exact minimal changes for Big Pickle 01:

1. Fail fast on missing internal key. In `app/settings.py::Settings.validate`,
   add next to the existing `BUILD_PROVIDER=http` check:

   ```python
   if self.build_provider == "http" and not self.internal_service_token:
       raise RuntimeError("INTERNAL_SERVICE_TOKEN is required when BUILD_PROVIDER=http")
   ```

2. Raise the read timeout. Add to `app/settings.py` near `build_service_url`:

   ```python
   build_service_read_timeout_seconds: float = field(
       default_factory=lambda: max(
           60.0, float(os.getenv("BUILD_SERVICE_READ_TIMEOUT_SECONDS", "1080"))
       )
   )
   ```

   In `app/adapters/build_provider.py::HttpBuildServiceClient.__init__`,
   replace `timeout=max(settings.http_read_timeout_seconds, 60.0)` with
   `timeout=max(settings.build_service_read_timeout_seconds, 60.0)`. Keep
   `connect=settings.http_connect_timeout_seconds`. `1080` s exceeds the
   worst-case server chain (1020 s plus overhead). No retry wrapper is needed;
   AI_Web's repair loop already re-invokes verification.

3. Preview integration is optional but not present in AI_Web. If previews must
   come from Build Service, add client methods to `HttpBuildServiceClient`
   using `_headers()` and the same timeout: `POST /preview/start` with
   `{"run_id", "files", "sandbox_id"}`, `GET /preview/status?run_id=`,
   `GET /preview/url?run_id=`, `POST /preview/stop` with `{"run_id"}`. Do not
   expect `BuildResult.preview_url` to be populated; `/builds` always returns
   `null`. Keep `ENABLE_LOCAL_PREVIEW_RUNNER=false` for untrusted generated
   code; AI_Web's `app/preview_runtime.py` executes on the host.

## Actual test results

Commands run from `backend/build-service` with
`PYTHONPATH=<temp deps>;<build-service root>` (Daytona 2.18.0 was installed
into an isolated temp directory because it was missing from the interpreter):

- Baseline: `python -m pytest -q` -> **33 passed in 1.45s**.
- After changes: `python -m pytest -q` -> **39 passed in 1.92s**.

Local versions: pytest 9.2.0, fastapi 0.166.0, pydantic 2.14.4, httpx 0.29.0,
daytona 2.18.0 (pinned requirements are pytest 8.4.2 / fastapi 0.168.3).
All tests are mocked: no Daytona credentials, no live sandbox, no LLM calls,
no persistent database writes. No live Daytona verification was repeated.

New tests: DTO field sets and source-hash parity with AI_Web; uncommitted
candidate with `revision_id="local"` accepted without revision lookup;
invalid payload and malformed JSON return 422; expired preview session is
deleted and cannot yield a signed URL.

## Remaining blockers

1. **AI_Web timeout mismatch** (must fix before HTTP integration): default
   60 s read timeout versus multi-minute builds. Apply AI_Web changes 1–2
   above.
2. **Preview client absent in AI_Web** (only if live previews are in scope):
   Build Service endpoints are ready; AI_Web has no adapter calls and `/builds`
   returns `preview_url: null`.
3. **`BUILD_TIMEOUT_SECONDS` not enforced globally**: only per-step Daytona
   timeouts are active. Decide whether to add a global deadline or remove the
   misleading setting; no server change was made in this pass.
4. **OpenAPI does not document the `/builds` body or API-key scheme** because
   the endpoint parses a raw `Request`. Runtime behavior is tested and the
   contract is in `app/models.py`; optional docs-only improvement.
5. **Live Daytona not verified in this pass** by instruction; mocked tests
   cover upload/install/build/cleanup/failure paths only.

## Changes in this worktree

- `backend/build-service/app/main.py`: malformed/non-object JSON bodies now
  return 422 instead of 500 on `/builds` and preview endpoints.
- `backend/build-service/app/preview.py`: enforce preview TTL; expired sessions
  are deleted on access and never reused.
- `backend/build-service/tests/test_contract.py`: new contract/hash/candidate/
  failure-path tests.
- `backend/build-service/tests/test_preview.py`: expired-session regression
  test.
- This document. No files outside `backend/build-service/**` and this document
  were changed. No commit, merge, push, or branch switch was performed.
