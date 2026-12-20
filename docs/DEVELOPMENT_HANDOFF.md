# Site Studio development handoff

Updated 2026-12-21. Branch: `feat/backend-api`. This branch starts from `origin/develop` at `b16f651`.

## Current status

- Frontend: existing Next.js prototype in `frontend/`. It runs independently; the active WebX UI still uses local state. Its retained API client is disconnected until `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is set and matching endpoints exist.
- Database: PostgreSQL 16 schema and migrations `0001`–`0005` are committed. See `backend/db/README.md` and `DATABASE_CONTEXT.md` for the effective schema and security contract. The migration files were not changed during B01.
- Workspace Service: B01 FastAPI foundation in `backend/workspace-service/`. It provides `GET /health`, `/docs`, `/openapi.json`, environment configuration, explicit CORS origins, safe client error responses, and logging. Health means application liveness only; it does not check the database or agent.
- Integration: no database connection, authentication, project API, Agent Service, Build Service, Redis, or frontend connection yet.

## Next task and blockers

B02 should introduce the first database-backed Workspace Service capability. Read the final role and transaction-local identity contract in `backend/db/README.md` before choosing connections or endpoints. Define the API and authentication boundary before exposing tenant data. There is no B01 blocker. Docker Desktop is needed only to provision or test PostgreSQL locally.

## Resume on another Windows machine

Prerequisites: Git, Python 3.11 or newer, Node.js and npm compatible with `frontend/package.json`, and Docker Desktop for PostgreSQL 16 work. From a PowerShell 5.1 terminal:

```powershell
git clone https://github.com/Anu8hav/Site-Studio.git
Set-Location .\Site-Studio
git fetch origin
git switch --track origin/feat/backend-api

Set-Location .\backend\workspace-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`. Run the frontend in another terminal:

```powershell
Set-Location .\Site-Studio\frontend
npm ci
npm run dev
```

The `Set-Location` path above assumes the second terminal starts in the clone's parent directory. If it starts elsewhere, use the clone's absolute path. The frontend defaults to port 3000.

## Database provisioning and migrations

The database is independent of B01. Docker Desktop must be running. From the repository root, provision a disposable PostgreSQL 16 container and apply migrations in order:

```powershell
$Name = "sitestudio-pg16-local-$([guid]::NewGuid().ToString('N').Substring(0,8))"
$Pw = "ph_$([guid]::NewGuid().ToString('N').Substring(0,12))"
docker run -d --name $Name -e POSTGRES_USER=ph1 -e POSTGRES_PASSWORD=$Pw -e POSTGRES_DB=postgres postgres:16
docker exec $Name pg_isready -U ph1 -d postgres
docker exec $Name psql -U ph1 -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE sitestudio;"
Get-Content .\backend\db\migrations\0001_baseline.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0002_integrity.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0003_rbac_rls.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0004_privacy.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0005_security_final.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
```

For a fresh disposable acceptance run instead, use `python backend/db/tests/run_acceptance.py` from the root. See `backend/db/README.md` for role provisioning, verification, cleanup, and existing-data migration caveats. The commands above create a local database only; they do not transfer data from this machine.

## Configuration

`backend/workspace-service/.env.example` lists all B01 environment variables: `APP_NAME`, `APP_DESCRIPTION`, `APP_VERSION`, `ENVIRONMENT`, `LOG_LEVEL`, and `CORS_ORIGINS`. Copy it to ignored `.env` and set explicit allowed origins. B01 requires no database credential or API key. `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is an optional frontend variable for the retained API client; the active prototype does not use that client yet. Keep any real credentials outside Git.

Local `.env` files, virtual environments, `node_modules`, caches, Docker container state, and local database contents do not transfer through Git. Recreate them on the new machine.
