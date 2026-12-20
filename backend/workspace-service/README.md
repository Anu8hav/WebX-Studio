# Workspace Service (B01 foundation)

Minimal runnable FastAPI service for Site Studio. B01 provides liveness/docs/config only.

## Scope
- Includes: FastAPI app metadata, env config, configurable CORS, `GET /health`, OpenAPI/Swagger, safe error handling, minimal logging, health tests.
- Excludes (later milestones): DB connectivity, auth, workspace/project endpoints, agent/build services, Redis, Docker.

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
- Swagger: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`

Health confirms application liveness only (no DB/agent readiness).

## Tests
```powershell
Set-Location D:\projects\Webx-Studio\backend\workspace-service
.\.venv\Scripts\python -m pytest -q
```
```bash
cd /path/to/Webx-Studio/backend/workspace-service
.venv/bin/python -m pytest -q
```

## Notes
- `.env` and `.venv` are ignored by repository `.gitignore`.
- Errors return safe JSON messages; secrets/stack traces are not exposed to clients.