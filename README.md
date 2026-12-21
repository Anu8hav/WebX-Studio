# Site Studio Agent Orchestrator

A headless six-agent web application orchestrator locked to the **Vue.js 3 (Vite + TypeScript) + FastAPI + SQLAlchemy (SQLite local / PostgreSQL production)** stack — implemented in **Python (`.py`)** with **FastAPI + LangGraph + SQLite checkpoints**, hybrid **Ollama (`qwen2.5-coder:7b`) + Gemini API** routing, redacted **LangSmith** tracing, sandboxed **live preview**, and ZIP export.

## Quick Start (Local Python)

### Windows (PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to configure OLLAMA_BASE_URL, optional GEMINI_API_KEY, and optional LANGSMITH_TRACING/LANGSMITH_API_KEY
python run_local.py
```

### macOS / Linux
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env to configure OLLAMA_BASE_URL, optional GEMINI_API_KEY, and optional LANGSMITH_TRACING/LANGSMITH_API_KEY
python run_local.py
```

Open:
- **API Base**: `http://127.0.0.1:8001/`
- **API Docs (Swagger)**: `http://127.0.0.1:8001/docs`
- **Health Check**: `http://127.0.0.1:8001/health`

Run tests:
```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## Documentation
- [`docs/END_TO_END_PLAYBOOK.md`](docs/END_TO_END_PLAYBOOK.md) — Master checklist from clone through local run, Docker, live preview, and testing.
- [`docs/COMPLETE_LOCAL_GUIDE.md`](docs/COMPLETE_LOCAL_GUIDE.md) — Install guide, `.env` reference table, module overview, and troubleshooting.
- [`docs/WORKFLOW_WALKTHROUGH.md`](docs/WORKFLOW_WALKTHROUGH.md) — Stage-by-stage walkthrough of the six-agent pipeline and human approval gates.
- [`docs/LOCAL_OLLAMA_SETUP.md`](docs/LOCAL_OLLAMA_SETUP.md) — Pull, tune, and verify local **`qwen2.5-coder:7b`**.
- [`docs/LIVE_PREVIEW_ARCHITECTURE.md`](docs/LIVE_PREVIEW_ARCHITECTURE.md) — Live preview runner, `httpx` proxy, and Docker Compose guide.
- [`docs/SERVICE_INTEGRATION_CONTRACT.md`](docs/SERVICE_INTEGRATION_CONTRACT.md) — Adapter contract for persistence and build providers.

## Python Project Layout
```text
run_local.py                 # Local launcher (checks Python 3.11+, starts Uvicorn on port 8001)
requirements.txt             # Runtime Python dependencies
requirements-dev.txt         # Dev/test dependencies
Dockerfile                   # Production container (HEALTHCHECK -> /health)
docker-compose.yml           # Orchestrator compose config
docker-compose.preview.yml   # Optional preview compose config
.env.example                 # Environment variable template (Ollama, Gemini, LangSmith, DB)
app/
  main.py                    # FastAPI app, /health, SSE progress stream, preview proxy, ZIP export
  settings.py                # Environment-driven Settings (.env)
  schemas.py                 # Strict Pydantic v2 contracts
  policy.py                  # Stack gate, path normalization, dependency allowlists
  compliance.py              # India DPDP Act 2023 & EU GDPR compliance checks
  prompts.py                 # Six CO-STAR agent prompts with diverse design archetypes & WCAG 2.1 AA
  graph.py                   # LangGraph StateGraph with SQLite checkpoints & 2 human gates
  llm_router.py              # Hybrid Ollama + Gemini free-tier router with per-role temperatures
  model.py                   # Structured model adapters
  checkpoints.py             # Batch checkpoint storage
  preview_runtime.py         # No-Docker live preview runner (SQLAlchemy SQLite/Postgres + httpx proxy)
  verification.py            # Static verifier (ast.parse, runtime safety, /health, a11y, compliance)
  store.py                   # SQLite WAL RunStore with idempotency & event sequencing
  zip_export.py              # Safe in-memory ZIP archive builder
  adapters/
    tracing.py               # Redacted LangSmith HTTP trace exporter (POST /runs)
    persistence.py           # Local SQLite vs remote Workspace Service adapter
    build_provider.py        # Static / HTTP / Daytona build provider boundary
    models.py                # Shared adapter DTOs
tests/
  test_orchestration.py      # Unit & end-to-end API tests
benchmark/
  tasks.json                 # Fixed evaluation tasks
docs/                        # Local, workflow, Ollama, preview, and integration docs
```
