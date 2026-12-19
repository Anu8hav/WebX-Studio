# Site Studio Orchestrator

An enterprise-structured six-agent web application orchestrator locked to the **Vue.js 3 (Vite) + FastAPI + PostgreSQL** stack — built primarily in **Python (`.py`)** with **FastAPI + LangGraph + SQLite checkpoints** for your local system and **Ollama (`qwen2.5-coder:7b`)**, with instant sandboxed **live preview**, ZIP export, and **Microsoft Azure** deployment guides.

## Start Here (Local Python — Recommended)

### Windows (PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set OLLAMA_BASE_URL=http://127.0.0.1:11434 for live qwen2.5-coder:7b
python run_local.py
```

### macOS / Linux
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env to set OLLAMA_BASE_URL=http://127.0.0.1:11434 for live qwen2.5-coder:7b
python run_local.py
```

Open:
- **Studio Workspace UI (Prompt + Code + Live Preview)**: `http://127.0.0.1:8000/`
- **API Docs (Swagger)**: `http://127.0.0.1:8000/docs`
- **Health Check**: `http://127.0.0.1:8000/healthz`

Run tests:
```bash
python -m unittest discover -s tests -v
```

> **Note about AI Studio Cloud Preview**: Because AI Studio's hosted preview container runs Node.js 22 only, a small TypeScript mirror (`server.ts` + `src/`) stays alongside the Python app so the workspace renders live inside AI Studio. When you download the ZIP to run locally, **use the Python `.py` files (`python run_local.py`)** — no Node.js is needed for the orchestrator.

## Documentation (Read Inside the App's Docs Tab or Here)
- [`docs/COMPLETE_LOCAL_GUIDE.md`](docs/COMPLETE_LOCAL_GUIDE.md) — **Start here.** Every prerequisite, install command (Windows/macOS/Linux), `.py` file explanation, `.env` table, running generated apps, and troubleshooting.
- [`docs/WORKFLOW_WALKTHROUGH.md`](docs/WORKFLOW_WALKTHROUGH.md) — Complete stage-by-stage workflow from prompt to Gate 1, code generation, verification, repair loop, live preview, Gate 2, ZIP export, and Azure production.
- [`docs/LOCAL_OLLAMA_SETUP.md`](docs/LOCAL_OLLAMA_SETUP.md) — Pull, tune, and verify local **`qwen2.5-coder:7b`**.
- [`docs/LIVE_PREVIEW_ARCHITECTURE.md`](docs/LIVE_PREVIEW_ARCHITECTURE.md) — Two-tier live preview system and iframe security boundary.
- [`docs/AZURE_DEPLOYMENT.md`](docs/AZURE_DEPLOYMENT.md) — Production Azure Container Apps, ACR, Key Vault, PostgreSQL Flexible Server, and GPU Ollama guide.

## Python Project Layout
```text
run_local.py               # One-command local launcher (checks Python 3.11+, starts Uvicorn)
requirements.txt           # Python dependencies (FastAPI, LangGraph, httpx, Pydantic, pytest)
app/
  main.py                  # FastAPI server, SSE stream, ZIP export, docs, UI mounting
  settings.py              # Environment configuration (.env)
  schemas.py               # Strict Pydantic v2 contracts
  policy.py                # Vue+FastAPI+Postgres gate, path checks, allowlists
  prompts.py               # Six CO-STAR prompts tuned for qwen2.5-coder:7b
  graph.py                 # LangGraph StateGraph with SQLite checkpoints & 2 human gates
  model.py                 # OllamaStructuredModel + LocalPreviewModel fallback
  preview_templates.py     # Zero-build preview.html & starter bundle fallback generator
  verification.py          # Static-only verifier with real Python ast.parse syntax check
  store.py                 # SQLite WAL RunStore with idempotency & event sequencing
  zip_export.py            # Safe in-memory ZIP archive builder
tests/
  test_orchestration.py    # Unit & end-to-end API tests
public/                    # Workspace UI (Live Preview, Code, Plan, Agents, Benchmark, Docs)
benchmark/tasks.json       # Five fixed evaluation tasks
docs/                      # Complete local, workflow, Ollama, preview, and Azure guides
```
