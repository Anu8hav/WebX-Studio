# Workspace Service (B01 foundation; B02 source proof; B04 DB boundary)

FastAPI service plus test-only source round-trip proof for Site Studio. B01 provides liveness/docs/config. B02 proves source persistence, restoration and ZIP export. B04 adds a reusable database boundary; the projects API remains a preserved integration proof.

## Scope
- Includes: FastAPI app metadata, env config, configurable CORS, `GET /health`, DB-aware `GET /ready`, OpenAPI/Swagger, safe error handling, minimal logging; validated, separate auth/runtime DB sessions with transaction-local identity; `GET /projects`; B02 source-tree persistence/restore/ZIP proof tests.
- Excludes (later milestones): production ZIP endpoints, project creation, agent/build services, Redis, Docker packaging, browser-facing frontend wiring.

## Requirements
- Python 3.11+ (verified with Python 3.11.9).
- Isolated virtual environment.

## Environment variables
Copy `.env.example` to `.env` and adjust values. No credentials required.

- `APP_NAME` - service name shown in OpenAPI.
- `APP_DESCRIPTION` - OpenAPI description.
- `APP_VERSION` - service version.
- `ENVIRONMENT` - environment label (e.g. development).
- `LOG_LEVEL` - Python log level (INFO, DEBUG, etc.).
- `CORS_ORIGINS` - comma-separated allowed origins (explicit; no wildcard default).
- `RUNTIME_DATABASE_DSN` - DSN for `site_studio_runtime`; never exposed to browsers.
- `AUTH_DATABASE_DSN` - DSN for `site_studio_auth`; only `app.auth_lookup` is called through it.
- `AUTH_FAILURE_LIMIT`, `AUTH_FAILURE_WINDOW_SECONDS` - per-process Basic-auth failure ceiling.

Both DSNs are required for `/projects` and `/ready`; they must use different database roles. `GET /health` stays public and liveness-only. Invalid or unreachable DB configuration returns a safe `503` without credentials in the response.

## Setup (Windows PowerShell 5.1)
```powershell
Set-Location D:\projects\Webx-Studio\backend\workspace-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env  # if needed
```

## Setup (macOS/Linux)
```bash
cd /path/to/Webx-Studio/backend/workspace-service
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env  # if needed
```

## Run (development, port 8000)
Windows PowerShell:
```powershell
Set-Location D:\projects\Webx-Studio\backend\workspace-service
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

macOS/Linux:
```bash
cd /path/to/Webx-Studio/backend/workspace-service
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Verify
- Health: `GET http://127.0.0.1:8000/health` -> `{"status":"ok","service":"workspace-service"}`
- Readiness: `GET http://127.0.0.1:8000/ready` -> `{"status":"ok","database":"ok"}` when both configured DB roles connect
- Swagger: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`

Health confirms application liveness only (no DB/agent dependency). Readiness checks DB configuration and connectivity only; it does not verify schema grants or agent services.

### Preserved projects API on the B04 database boundary
- `GET /projects` requires HTTP Basic credentials (`email` as username).
- Credentials are verified with `app.auth_lookup` on the auth connection; passwords are checked with bcrypt outside SQL.
- Project reads use a separate runtime connection inside a transaction with `app.user_id` and `app.is_platform_admin=false`; no identity or admin flag is accepted from the caller.
- `app/database.py` owns DSN validation, short-lived connections, separate auth/runtime sessions, transaction-local identity and rollback/cleanup.
- Missing, inactive, erased or wrong-credential accounts get the same `401 Invalid credentials`.
- Responses expose real DB columns: `id`, `workspace_id`, `created_by`, `name`, `description`, `framework`, `status`, `created_at`, `updated_at`.
- The failure limiter is per service process. Use TLS and a shared limiter before multi-instance production use.
- The retained frontend client still expects its provisional `ProjectSummary` shape and is not connected; do not set its base URL against this API yet.

## Tests
```powershell
Set-Location D:\projects\Webx-Studio\backend\workspace-service
.\.venv\Scripts\python -m pytest -q
```
```bash
cd /path/to/Webx-Studio/backend/workspace-service
.venv/bin/python -m pytest -q
```

The default suite needs no database. The preserved projects-API integration test reuses `backend/db/tests/run_acceptance.py` to provision a disposable PG16 cluster, applies migrations `0001`–`0007` and every existing SQL suite, then exercises FastAPI against the real `site_studio_auth` and `site_studio_runtime` roles:

```bash
cd /path/to/Webx-Studio/backend/workspace-service
RUN_DB_INTEGRATION=1 .venv/bin/python -m pytest -q tests/test_projects_db.py
```

### Current B02 source round-trip proof

Gated test; no production endpoint or frontend change. It provisions disposable PG16, applies the approved migrations untouched, writes a reviewed Vue + FastAPI + PostgreSQL task-manager source tree through `site_studio_runtime`, then verifies revisions, rollback, isolation, restart persistence, SHA-256 restore/ZIP equality, manifests, FastAPI CRUD and `vite build`. Srudeep's generated application was not available locally; only the handoff confirming the stack was present.

```bash
cd /path/to/Webx-Studio/backend/workspace-service
python -m pip install -r tests/requirements-b02.txt
RUN_B02_PROOF=1 .venv/bin/python -m pytest -q -s tests/test_b02_source_restore.py
```

## Notes
- `.env` and `.venv` are ignored by repository `.gitignore`.
- Errors return safe JSON messages; secrets/stack traces are not exposed to clients.