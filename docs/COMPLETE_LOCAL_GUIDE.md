# Complete Local Setup Guide (Python `.py` Edition)

Everything you need to install, configure, understand, run, and test **Site Studio Orchestrator** on your own laptop using pure **Python (`.py`)**, **FastAPI**, **LangGraph**, **SQLite**, and local **Ollama (`qwen2.5-coder:7b`)**.

---

## 1. Prerequisites
Before you begin, install these tools on your system:
1. **Python 3.11 or newer** — Check with `python --version` (or `py -3.11 --version` on Windows).
2. **Ollama** — Download from `https://ollama.com` so all six agents can call `qwen2.5-coder:7b` locally.
3. **Optional (only if running the generated apps full-stack)**:
   - **Node.js 20+** (for running the generated `frontend/` Vue 3 Vite app)
   - **PostgreSQL 15+** (for running the generated `backend/` FastAPI database)
4. **Hardware recommendation for `qwen2.5-coder:7b`**:
   - Recommended: 8 GB+ GPU VRAM (NVIDIA/Apple Silicon) and 16 GB RAM
   - Minimum: 16 GB RAM on CPU (responses take longer; increase `MODEL_TIMEOUT_SECONDS=300` in `.env`)

---

## 2. Step-by-Step Installation

### Windows (PowerShell)
```powershell
# 1. Unzip the downloaded project and open PowerShell inside the folder
cd Site_Studio_Orchestrator

# 2. Create a Python 3.11 virtual environment
py -3.11 -m venv .venv

# 3. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# 4. Upgrade pip and install all required Python packages
python -m pip install --upgrade pip
pip install -r requirements.txt

# 5. Copy the example environment file
Copy-Item .env.example .env
```

> If PowerShell blocks `Activate.ps1`, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### macOS / Linux (Bash or Zsh)
```bash
# 1. Unzip and enter the project directory
cd Site_Studio_Orchestrator

# 2. Create and activate a virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 3. Upgrade pip and install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. Copy the example environment file
cp .env.example .env
```

---

## 3. Install & Connect Local Ollama (`qwen2.5-coder:7b`)

```bash
# Download the model (~4.7 GB)
ollama pull qwen2.5-coder:7b

# Confirm it is installed
ollama list

# Start Ollama (skip if already running as a desktop service)
ollama serve
```

Test that Ollama responds in a second terminal:
```bash
curl http://127.0.0.1:11434/api/tags
```

Now open `.env` and set:
```env
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
API_KEY=

# Connect all six agents to your local qwen2.5-coder:7b model:
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_API_KEY=
OLLAMA_THINK=false
OLLAMA_NUM_CTX=16384
MODEL_TIMEOUT_SECONDS=180

# Storage & bounded repair loop
SITE_STUDIO_STATE_DIR=./state
MAX_REPAIRS=1
MAX_RUNS_PER_PROCESS=4
MAX_RUN_DURATION_SECONDS=900
```

> **Tip**: Leave `OLLAMA_BASE_URL=` blank if you want to test the UI, approval gates, live preview, and ZIP export right away using the built-in **Local Preview Adapter** (no GPU needed).

---

## 4. Start the Python Orchestrator

### Option A: Friendly Launcher (Recommended)
```bash
python run_local.py
```

### Option B: Direct Uvicorn Command
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open these URLs in your browser:
- **Studio Workspace UI (Prompt + Code + Live Preview)**: `http://127.0.0.1:8000/`
- **Interactive OpenAPI / Swagger Docs**: `http://127.0.0.1:8000/docs`
- **Health Check JSON**: `http://127.0.0.1:8000/healthz`

> Note: When running inside AI Studio cloud preview, the platform automatically runs the Node.js mirror (`server.ts`) on port `3000`. On your local computer, you only need Python (`python run_local.py`) — Node.js is NOT required to run the orchestrator itself.

---

## 5. What Every Python File Does

| File | Responsibility |
| --- | --- |
| `run_local.py` | Friendly startup script that checks Python 3.11+, prints active mode (Ollama vs Preview Adapter), and launches Uvicorn on `http://127.0.0.1:8000`. |
| `app/main.py` | FastAPI web server. Serves the `public/` UI, mounts all `/v1/*` API endpoints, SSE progress stream, ZIP export, and optional `X-API-Key` security. |
| `app/settings.py` | Loads `.env` variables safely into a frozen `Settings` dataclass and validates production rules (requires `API_KEY` when `APP_ENV=production`). |
| `app/schemas.py` | Strict Pydantic v2 data contracts for user requests, architecture plans, code bundles, manual checks, quality findings, and API responses. |
| `app/policy.py` | Security gate: blocks requests asking for non-Vue/FastAPI stacks (HTTP 422), blocks path traversal/credential files, and enforces npm/Python allowlists. |
| `app/prompts.py` | All six CO-STAR agent instruction templates (`SUPERVISOR`, `ARCHITECT`, `GENERATOR`, `TESTER`, `DEBUGGER`, `QUALITY`) tuned specifically for `qwen2.5-coder:7b`. |
| `app/graph.py` | Real LangGraph `StateGraph` coordinating the 6 agents with persistent SQLite checkpoints (`AsyncSqliteSaver`), 2 human interrupts, heartbeats, and repair limits. |
| `app/model.py` | `OllamaStructuredModel` (calls `/api/chat` with JSON schema, `num_ctx`, fence stripping, 3 retries on 502/503/504, no `num_predict` cap) + `LocalPreviewModel` fallback. |
| `app/preview_templates.py` | Generates polished domain-aware Vue 3 + FastAPI + PostgreSQL + `frontend/preview.html` bundles when `OLLAMA_BASE_URL` is blank. |
| `app/verification.py` | Static-only checker: authorized paths, 11 required starter files, manifest allowlists, real Python `ast.parse` syntax checks, and Vue declaration check. |
| `app/store.py` | Thread-safe SQLite WAL database (`state/orchestrator.sqlite3`) storing runs, SHA-256 idempotency records, ordered progress events, and restart recovery. |
| `app/zip_export.py` | Safe in-memory PKZIP builder (`zipfile`) backing `GET /v1/runs/{run_id}/export.zip`. |
| `tests/test_orchestration.py` | Automated test suite covering prompts, policy gates, AST verification, ZIP export, SQLite idempotency, and end-to-end API flow. |

---

## 6. Run the Automated Tests
With your virtual environment active:
```bash
python -m unittest discover -s tests -v
```
Or with pytest:
```bash
pytest -v
```

---

## 7. Run a Generated App Locally (After Clicking "Download ZIP")
Once you approve a run and download the generated `<app-name>.zip`:

```bash
# 1. Extract the ZIP
unzip your-app.zip -d my-generated-app
cd my-generated-app

# 2. Fast instant preview (no install required!)
# Just double-click frontend/preview.html in any browser!

# 3. Full Backend (FastAPI + PostgreSQL)
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
export DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/appdb"
python seed.py
uvicorn app.main:app --reload --port 8000

# 4. Full Frontend (Vue 3 + Vite) — in a second terminal
cd my-generated-app/frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests directly to your FastAPI server on port `8000`.

---

## 8. Environment Variables Reference

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` when deploying (requires `API_KEY`). |
| `APP_HOST` | `127.0.0.1` | Bind address (`0.0.0.0` inside Docker/Azure). |
| `APP_PORT` | `8000` | Port for the Python FastAPI server. |
| `API_KEY` | *(empty)* | Optional shared key required in `X-API-Key` header. |
| `OLLAMA_BASE_URL` | *(empty)* | Set to `http://127.0.0.1:11434` for live `qwen2.5-coder:7b`. |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Local Ollama model tag shared by all 6 agents. |
| `OLLAMA_API_KEY` | *(empty)* | Optional Bearer token if Ollama sits behind a reverse proxy. |
| `OLLAMA_THINK` | `false` | Keep `false` for faster structured JSON responses. |
| `OLLAMA_NUM_CTX` | `16384` | Context window sent to Ollama (reduce to `8192` on 8 GB VRAM). |
| `MODEL_TIMEOUT_SECONDS` | `180` | Per-agent HTTP timeout (increase to `300` on CPU-only laptops). |
| `SITE_STUDIO_STATE_DIR` | `./state` | Directory holding `orchestrator.sqlite3` and `checkpoints.sqlite`. |
| `MAX_REPAIRS` | `1` | Repair attempts allowed (hard-clamped between `0` and `2`). |
| `MAX_RUNS_PER_PROCESS` | `4` | Max concurrent runs per worker process. |
| `MAX_RUN_DURATION_SECONDS` | `900` | Hard wall-clock deadline for one complete run. |

---

## 9. Troubleshooting Common Issues
- **`Ollama transport failed (ConnectError)`**: Make sure Ollama is running (`ollama serve`) and `OLLAMA_BASE_URL=http://127.0.0.1:11434` matches the running port.
- **`Ollama returned HTTP 404`**: You haven't pulled the model yet. Run `ollama pull qwen2.5-coder:7b`.
- **`Ollama request timed out`**: On CPU-only laptops, large code bundles take longer. Increase `MODEL_TIMEOUT_SECONDS=300` and lower `OLLAMA_NUM_CTX=8192`.
- **`Ollama JSON did not conform to the requested output schema`**: Retry the run with a slightly clearer/smaller prompt, or ensure `OLLAMA_THINK=false`.
- **`Address already in use` on port 8000**: Stop the previous uvicorn process or change `APP_PORT=8001` in `.env`.
- **`HTTP 401 Invalid or missing API key`**: If you set `API_KEY` in `.env`, click **Service API key** in the Studio sidebar and paste the exact key.
- **`HTTP 422 I can currently generate projects using a Vue.js 3...`**: Remove explicit requests for React, Next.js, Django, Flask, Angular, etc. The stack is intentionally locked to Vue 3 + FastAPI + PostgreSQL for `qwen2.5-coder:7b` reliability.
- **Want to reset saved runs?** Stop the server and delete the `state/` folder. It is recreated automatically on next boot.
