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
- `SESSION_SECRET` - server-only secret used to sign user session JWTs; never exposed to browsers.
- `SESSION_TTL_SECONDS` - session TTL in seconds (default 3600).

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

## B05 + B06 + I03 endpoints

All endpoints below require a server-verified session (`Authorization: Bearer <session-token>`) obtained through B05, except the I02 read-only routes which keep their internal-key + delegated-JWT auth. No client-supplied identity or admin flag is ever trusted.

- `POST /auth/register` — `{email, password, full_name?}` → user profile. Open registration; password hashed with bcrypt via `app.auth_set_password`.
- `POST /auth/login` — `{email, password}` → `{access_token, token_type, expires_in, user}`. Failed attempts are rate-limited per client.
- `GET /auth/me` — server-verified current-user profile from the session token.
- `POST /auth/logout` — invalidates the session token (blocklisted in PostgreSQL).
- `POST /workspaces` — `{name, description?}` → workspace; bootstrap makes the caller its owner.
- `POST /projects` — `{workspace_id, name, description?, framework?}` → project **plus** an initial empty source snapshot (real project + snapshot identifiers).
- `GET /projects` — list accessible projects (Basic auth, preserved B04 route; RLS-scoped).
- `GET /projects/{project_id}` — project details.
- `PATCH /projects/{project_id}` — update name/description/framework.
- `POST /projects/{project_id}/reopen` — set status to `active`.
- `POST /projects/{project_id}/candidates` — `CandidateSnapshotPayload` → `{candidate_id}`. Stores an agent candidate snapshot separately from approved revisions.
- `PATCH /projects/{project_id}/files` — `CommitRevisionRequest` → `CommitRevisionResult`. Promotes a candidate to an immutable approved revision; rejects stale revisions (409), repeated/unauthorized promotion, and source-hash mismatches; commits are atomic.

`GET /health`, `GET /ready`, `GET /projects/{id}/files` and `POST /projects/{id}/files/batch` are unchanged from B01/B04/I02.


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

## I02 read-only Agent contracts

- `GET /projects/{project_id}/files` requires `revision_id=<snapshot UUID>` and `metadata_only=true`; `active_file` is optional. It returns the Agent `ProjectManifest` shape with file hashes, byte sizes, language metadata and `source_hash`, but no source content.
- `POST /projects/{project_id}/files/batch` accepts `{"revision_id": "<snapshot UUID>", "paths": [...]}` and returns `{"files": [{"path", "content", "content_hash"}]}`. It reads exact snapshot-pinned file revisions and verifies SHA-256 before returning anything.
- Both routes require `X-Internal-Service-Key` and a narrow RS256 `X-Delegation` JWT. The public verification key and policy are configured server-side; there is no token-issuing endpoint and the Agent never receives a signing key.
- Delegated identity is derived only from verified claims. Caller-supplied user/workspace/admin headers are ignored; membership, project/workspace relationship and run binding are rechecked through the restricted runtime role with `is_platform_admin=false`.
- Read limits: 25 paths per batch, 240 characters per path, 64 KiB request body, 400 KB response payload and 1000 manifest entries.
- `source_hash` follows `AI_Web/app/adapters/models.py::compute_source_hash`: canonical sorted `path`/`content_hash` pairs, JSON with `ensure_ascii=True`, compact separators and sorted keys, then SHA-256. An empty snapshot hashes `[]`, so `source_hash` is `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`. B06 must create that initial empty snapshot explicitly; migrations remain unchanged.

New environment variables: `INTERNAL_SERVICE_KEY`, `DELEGATION_PUBLIC_KEY` (PEM), `DELEGATION_ISSUER`, `DELEGATION_AUDIENCE`, `DELEGATION_AUTHORIZED_SERVICES` and `DELEGATION_READ_SCOPE`.

## Notes
- `.env` and `.venv` are ignored by repository `.gitignore`.
- Errors return safe JSON messages; secrets/stack traces are not exposed to clients.