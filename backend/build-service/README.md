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
- `POST /builds` — internal-auth; validate source, run static + Daytona runtime
  verification, classify failures, return a `BuildResult`.
- `POST /preview/start`, `GET /preview/status`, `GET /preview/url`,
  `POST /preview/stop` — internal-auth; disposable preview sandbox lifecycle
  with signed Daytona preview URLs.

Protected operations require `X-Internal-Service-Key`. Health/readiness are
public and never require authentication or expose secrets.

## Reused Daytona foundation

Adapted from reference Daytona commit `9f281cb` to the Daytona SDK 2.x `v0`
API (`Daytona().v0.create()`, `from daytona.v0 import SessionExecuteRequest`):

- `app/sandbox.py` — `DaytonaSandbox` + `sandbox_session()` (create/upload/exec/cleanup).
- `app/preview.py` — `PreviewManager` (start/status/stop/signed URL, bounded TTL).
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
- Signed preview tokens are not persisted.
- Sandbox permissions/network are controlled by the Daytona account; success
  never bypasses policy/compliance checks.
- Bounded request size, file count, per-file size, safe relative paths, no
  duplicates, source-hash binding, execution timeout and concurrent-build limit.
- Disposable verification sandboxes are deleted on success and failure.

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
| `BUILD_TIMEOUT_SECONDS` | `600` | Max sandbox command timeout |
| `MAX_CONCURRENT_BUILDS` | `4` | Concurrent build limit |
| `PREVIEW_TTL_SECONDS` | `3600` | Signed preview URL / session TTL |
| `PREVIEW_PORT` | `5173` | Vite port inside preview sandbox |
| `BACKEND_PORT` | `8000` | FastAPI port inside preview sandbox |
| `SITE_STUDIO_STATE_DIR` | `./state` | Local state directory |
| `DAYTONA_API_KEY` | (none) | Daytona SDK credential (runtime only, never in repo) |

## Docker

```powershell
docker build -t webx-studio-build-service backend/build-service
docker run -p 8002:8002 --env-file backend/build-service/.env webx-studio-build-service
```

`Dockerfile`, `.dockerignore` and `requirements.txt` are under `backend/build-service/`.
Root Docker Compose is intentionally not modified while other sessions are active.

## API contracts

`POST /builds` accepts `BuildRequest` and returns `BuildResult`. Preview
lifecycle endpoints accept/run on `run_id`. Signed preview URLs are valid for
`PREVIEW_TTL_SECONDS` and are never persisted. See `app/main.py` for exact
request/response shapes.
