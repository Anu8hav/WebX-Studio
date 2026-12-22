# Build Service (I06) — port 8002

FastAPI service that verifies and builds generated Site Studio candidates inside
disposable Daytona sandboxes. It is the HTTP provider targeted by
`AI_Web/app/adapters/build_provider.py::HttpBuildServiceClient` (`BUILD_PROVIDER=http`,
`BUILD_SERVICE_URL=http://127.0.0.1:8002`).

It mirrors the `BuildRequest` / `BuildResult` contracts in
`AI_Web/app/adapters/models.py` and is self-contained: AI_Web is not modified
and is not a dependency of this package.

## Scope

- `GET /health` — public liveness (no credentials, no secrets).
- `GET /ready` — public readiness (no DB dependency; no credentials).
- `POST /builds` — accept a keyed build request and verify its source in Daytona.
- `GET /builds/operations/{operation_id}` and `POST /builds/operations/{operation_id}/cancel`
  — inspect status, cancel execution, and confirm sandbox cleanup.
- `POST /preview/start`, `GET /preview/status`, `GET /preview/url`,
  `POST /preview/stop` — internal-auth; disposable preview sandbox lifecycle
  with signed Daytona preview URLs.

Protected operations require `X-Internal-Service-Key`. Health/readiness are
public and never require authentication or expose secrets.

## Reused Daytona foundation

Adapted from reference Daytona commit `9f281cb` to the Daytona SDK 2.x `v0`
API (`Daytona().v0.create()`, `from daytona.v0 import SessionExecuteRequest`):

- `app/sandbox.py` — Daytona sandbox creation, upload, execution and verified deletion.
- `app/operations.py` and `app/lifecycle.py` — durable operation state, deadlines, cancellation and recovery.
- `app/preview.py` — sandbox preview launch and short-lived signed URLs.
- `app/runtime_verification.py` — `verify_frontend_build()` (policy → install → build → import → tests).
- `app/policy.py` — path + dependency-manifest validation.
- Concrete reason for adaptation: the reference targets a pre-2.0 SDK whose
  `Daytona().create()` / root-exported symbols do not exist in Daytona 2.x.
  All logic, validation, failure classification and security properties are
  preserved.

Never imported: the obsolete orchestration graph or prototype frontend.

## Security boundaries

- Generated code executes only inside Daytona; never on the orchestration host.
- No platform credentials or `.env` contents are uploaded to a sandbox.
- Daytona API keys are never exposed in responses or persisted.
- Preview sandboxes are private. Signed preview links use a dedicated HTTPS domain,
  carry a port-scoped capability, and return with `Cache-Control: no-store`.
- Keep platform cookies, credentials, and trusted origins outside the preview domain.
  Exclude URL response bodies from gateway logging and tracing.
- Sandbox permissions/network are controlled by the Daytona account; success
  never bypasses policy/compliance checks.
- Bounded request size, file count, per-file size, safe relative paths, no
  duplicates, source-hash binding, execution timeout and concurrent-build limit.
- Daytona sandbox names are recorded before creation. Cleanup confirms deletion,
  retries failures in the background, and uses provider-side expiry as a backstop.

## Application database

The preview starts its FastAPI backend with a disposable SQLite preview
database (`DATABASE_URL=sqlite:///./site_studio_preview.db`). This is preview
lifecycle only, never authoritative application persistence:

- The platform PostgreSQL DSN is never injected.
- Generated applications never receive platform database credentials.
- SQLite is never silently substituted for required PostgreSQL persistence.
- `BuildResult.database_persistence` reports `not_run` unless a project-specific
  database is actually provisioned and verified.
- No privileged public database provisioning endpoint.

If project-specific PostgreSQL provisioning is not available yet, the dependency
is reported explicitly (`database_persistence: "not_run"` plus a warning).

## Setup (Windows PowerShell 5.1)

```powershell
Set-Location D:\projects\Webx-Studio\backend\build-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env  # adjust BUILD_SERVICE_INTERNAL_KEY
```

macOS/Linux:

```bash
cd /path/to/Webx-Studio/backend/build-service
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env  # adjust BUILD_SERVICE_INTERNAL_KEY
```

`.venv` and `.env` are gitignored. Keep secrets out of source control.

## Run (development, port 8002)

Windows PowerShell:

```powershell
Set-Location D:\projects\Webx-Studio\backend\build-service
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8002
```

macOS/Linux:

```bash
cd /path/to/Webx-Studio/backend/build-service
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8002
```

## Verify

```powershell
.\.venv\Scripts\python -m pytest -q
```

```bash
.venv/bin/python -m pytest -q
```

The default suite is fully mocked and needs neither Daytona nor LLM credentials.

Smoke checks:

- Health: `GET http://127.0.0.1:8002/health` -> `{"status":"ok","service":"build-service"}`
- Readiness: `GET http://127.0.0.1:8002/ready`
- OpenAPI: `http://127.0.0.1:8002/openapi.json`
- Swagger: `http://127.0.0.1:8002/docs`

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` requires `BUILD_SERVICE_INTERNAL_KEY` |
| `APP_HOST` | `127.0.0.1` | Bind host |
| `APP_PORT` | `8002` | Bind port |
| `BUILD_SERVICE_INTERNAL_KEY` | (none) | Internal service key for protected operations |
| `MAX_REQUEST_BYTES` | `1048576` | Max request body |
| `MAX_BUILD_FILES` | `200` | Max source files |
| `MAX_FILE_BYTES` | `1048576` | Max bytes per source file |
| `BUILD_TIMEOUT_SECONDS` | `600` | Whole build deadline, including queue and normal finalization. Also bounds preview startup. |
| `MAX_CONCURRENT_BUILDS` | `4` | Concurrent build limit |
| `PREVIEW_TTL_SECONDS` | `3600` | Preview session lifetime. Individual signed links last up to 60 seconds. |
| `DAYTONA_PREVIEW_DOMAIN` | `proxy.daytona.work` | Dedicated Daytona proxy DNS domain for preview host validation |
| `SITE_STUDIO_STATE_DIR` | `./state` | Retained local volume for the service-owned SQLite operation ledger |
| `DAYTONA_API_KEY` | (none) | Daytona SDK credential (runtime only, never in repo) |

Run one service replica with one Uvicorn worker and retain its state directory
across restarts. The service locks that directory for exclusive ownership.
Use a Daytona account and default snapshot dedicated to generated workloads.
Set the AI Build HTTP timeout above the Build deadline plus cleanup and response
overhead. An explicit cleanup request waits up to six seconds per batch and
reports unconfirmed cleanup while background retries continue.

## Docker

```powershell
docker build -t webx-studio-build-service backend/build-service
docker run -p 8002:8002 --env-file backend/build-service/.env -e SITE_STUDIO_STATE_DIR=/app/state -v webx-build-state:/app/state webx-studio-build-service
```

`Dockerfile`, `.dockerignore` and `requirements.txt` are under `backend/build-service/`.
Root Docker Compose is intentionally not modified while other sessions are active.

## API contracts

`POST /builds` accepts `BuildRequest` and requires `Idempotency-Key`.
The first complete request and completed replays return the original
`BuildResult` with HTTP 200. An in-flight replay returns HTTP 202 and its
`BuildOperation`. A changed request under the same key returns HTTP 409.
Query the operation after an uncertain response. A terminated operation with
no result returns HTTP 503 on POST replay and keeps its status on GET.

`POST /preview/start` requires `Idempotency-Key`, `project_id`, `run_id`,
`candidate_id`, `source_hash` and `files`. It validates the source hash before
creating a sandbox. Replays of active starts return the same metadata and
expiry. A new start cleans up the previous session before creating its
replacement. A terminal key cannot restart a preview. Recovery uses the
recorded binding and sandbox identity. Status, URL and stop use the existing
`run_id` interface.
