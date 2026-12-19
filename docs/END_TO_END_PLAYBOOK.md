# End-to-End Playbook: Clone Repo to Local Live Preview

This is the single master checklist for **Site Studio Orchestrator**. Follow it straight through from **Step 0** to **Step 9** — every command is copy-paste ready for running locally on your machine.

---

## Step 0: Install Required Tools (One-Time Setup)

Install these on your computer before starting:
1. **Git** — `https://git-scm.com/downloads`
2. **Python 3.11+** — `https://www.python.org/downloads/` *(Windows: check "Add python.exe to PATH")*
3. **Ollama** — `https://ollama.com/download` *(for running `qwen2.5-coder:7b` locally)*
4. **Docker Desktop** *(for containerized runs & Tier 2 full-stack live preview)* — `https://www.docker.com/products/docker-desktop/`
   - Windows: enable WSL2 first (`wsl --install` in Administrator PowerShell, then reboot).
5. **Node.js 20+** *(only needed if running a generated Vue 3 frontend directly without Docker)* — `https://nodejs.org/`

Verify your tools:
```bash
git --version
python --version        # or: py -3.11 --version  (Windows)
docker --version
docker compose version
ollama --version
```

---

## Step 1: Clone the Repository Locally

Replace `<REPO_URL>` with your GitHub repository URL (e.g., `https://github.com/srudeep47/Site_Studio_Orchestrator.git`), OR unzip your downloaded archive and `cd` into it:

```bash
git clone https://github.com/srudeep47/Site_Studio_Orchestrator.git
cd Site_Studio_Orchestrator
```

Check the key folders are present:
- `run_local.py` — One-command Python launcher
- `app/` — FastAPI server, LangGraph six-agent pipeline, Ollama adapter, policy, verifier, SQLite store, ZIP exporter
- `tests/` — Automated Python test suite
- `public/` — Studio UI (Prompt, Code Explorer, Live Preview, Agents, Benchmark, Docs)
- `Dockerfile`, `docker-compose.yml`, `docker-compose.preview.yml` — Container configs
- `requirements.txt` — Python dependencies
- `.env.example` — Environment template

---

## Step 2: Create Your `.env` File

### Windows (PowerShell)
```powershell
Copy-Item .env.example .env
```

### macOS / Linux
```bash
cp .env.example .env
```

Open `.env` in your editor and pick **ONE** of the two modes below:

- **Mode A — Running Python directly on your laptop (Recommended for fast dev):**
  ```env
  APP_ENV=development
  APP_HOST=127.0.0.1
  APP_PORT=8000
  API_KEY=

  OLLAMA_BASE_URL=http://127.0.0.1:11434
  OLLAMA_MODEL=qwen2.5-coder:7b
  OLLAMA_THINK=false
  OLLAMA_NUM_CTX=16384
  MODEL_TIMEOUT_SECONDS=180
  MAX_REPAIRS=1
  ```
- **Mode B — Running inside Docker Compose:**
  Change ONLY `APP_HOST` and `OLLAMA_BASE_URL`:
  ```env
  APP_HOST=0.0.0.0
  OLLAMA_BASE_URL=http://ollama:11434
  ```
- **Quick UI test without a GPU / Ollama?** Leave `OLLAMA_BASE_URL=` blank — Site Studio automatically switches to its built-in **Local Preview Adapter**.

> Laptop CPU tip: If you have no dedicated GPU, set `OLLAMA_NUM_CTX=8192` and `MODEL_TIMEOUT_SECONDS=300`.

---

## Step 3: Start Site Studio & Connect `qwen2.5-coder:7b`

Pick **Option A (Native Python)** OR **Option B (Docker Compose)**.

### Option A: Native Python (Windows PowerShell)
```powershell
# 1. Create and activate virtual environment
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Pull and start local Ollama model (in a second terminal if needed)
ollama pull qwen2.5-coder:7b
ollama serve

# 4. Launch Site Studio Orchestrator
python run_local.py
```

### Option A: Native Python (macOS / Linux)
```bash
# 1. Create and activate virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install Python dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Pull and start local Ollama model (in a second terminal if needed)
ollama pull qwen2.5-coder:7b
ollama serve

# 4. Launch Site Studio Orchestrator
python run_local.py
```

### Option B: Docker Compose (All Platforms)
```bash
# 1. Build and start Ollama + Python Orchestrator together
docker compose up --build -d

# 2. Download qwen2.5-coder:7b inside the Ollama container (first time only)
docker compose exec ollama ollama pull qwen2.5-coder:7b

# 3. Watch logs (optional — press Ctrl+C to stop watching)
docker compose logs -f orchestrator
```

---

## Step 4: Verify Everything Is Connected

Run these checks in your terminal:

```bash
# Check Ollama has the model loaded
curl http://127.0.0.1:11434/api/tags

# Check Site Studio Orchestrator health
curl http://127.0.0.1:8000/healthz
```

Expected `/healthz` output:
```json
{
  "status": "ok",
  "stack": "vue-fastapi-postgres",
  "model_mode": "ollama",
  "model_name": "qwen2.5-coder:7b",
  "api_key_required": false
}
```

Open in your browser:
- **Studio Workspace UI**: `http://127.0.0.1:8000/`
- **Interactive API Docs (Swagger)**: `http://127.0.0.1:8000/docs`

---

## Step 5: Run the Automated Test Suite

Verify policy rules, static verification (`ast.parse`), SQLite idempotency, ZIP export, and the full end-to-end API flow:

```bash
# Native Python (with .venv activated)
python -m unittest discover -s tests -v

# OR inside Docker Compose
docker compose exec orchestrator python -m unittest discover -s tests -v
```

---

## Step 6: Generate a Website & Walk Through Both Approval Gates

1. Open **`http://127.0.0.1:8000/`**.
2. Confirm the label next to the prompt box says **`Ollama live`** (or `Preview adapter` if `OLLAMA_BASE_URL` is blank).
3. Enter a website prompt (for example, *"Build a product catalog where users can create products with name and price, then filter by category."*), OR go to the **Benchmark** tab and click **Run task** on any of the 5 fixed tasks.
4. Click **Generate**.
5. **Wait for Gate 1 (`Plan Approval`)**:
   - `01 Supervisor` scopes the request.
   - `02 Architecture` creates the entities, pages, REST API routes, and acceptance checks.
   - Review the **Plan & Checks** tab, then click **Approve plan**.
6. **Code Generation & Static Verification**:
   - `03 Code generation` emits the 11 required Vue 3 + FastAPI + PostgreSQL files **plus** `frontend/preview.html` and `README.md`.
   - `04 Testing` runs static-only checks (paths, required files, dependency allowlists, real Python `ast.parse()`, Vue declaration).
   - If any check fails, `05 Debugging` repairs it automatically up to `MAX_REPAIRS`.
   - `06 Code quality` reviews for blockers.
7. **Gate 2 (`Candidate Review`)**:
   - Interact directly with your generated app inside the **Live Preview** tab (create/edit/delete records, search, filter).
   - Test **Desktop**, **Tablet (768px)**, and **Mobile (390px)** viewports, **Expand**, and **Save HTML**.
   - Inspect and copy source files in the **Code** tab.
   - Click **Download ZIP** in the top-right bar to save `<app-name>.zip`.
   - Click **Approve** (or **Reject**) to finish the run.

---

## Step 7: Run the Generated App Full-Stack (Tier 2 Docker Live Preview)

To test the **real** Vue 3 frontend + FastAPI backend + PostgreSQL 16 database inside isolated containers:

```bash
# 1. Unzip the file you downloaded from "Download ZIP"
unzip <app-name>.zip -d ./preview-run

# 2. Copy the isolated preview Compose file into it
# Windows PowerShell:
Copy-Item docker-compose.preview.yml .\preview-run\
# macOS / Linux:
cp docker-compose.preview.yml ./preview-run/

# 3. Start PostgreSQL + FastAPI + Vue 3 in Docker
cd ./preview-run
docker compose -f docker-compose.preview.yml up --build
```

Open **`http://127.0.0.1:5173/`** in your browser.

Verify database persistence across API restarts:
```bash
# After creating a record in the browser UI:
docker compose -f docker-compose.preview.yml restart backend
# Refresh http://127.0.0.1:5173/ — your record should still be there!
```

When finished, tear down the temporary containers AND database cleanly:
```bash
docker compose -f docker-compose.preview.yml down -v
cd ..
```

---

## Step 8: Push Changes Back to GitHub (Optional)

Always confirm `.env` and `state/` are ignored by `.gitignore` before committing:

```bash
git status
git add .
git commit -m "Update Site Studio orchestrator, Docker preview setup, and docs"
git push origin main
```

---

## Step 9: Shut Down / Clean Up Local Environment

```bash
# If using native Python:
# Press Ctrl+C in the terminal running run_local.py, then:
deactivate

# If using Docker Compose (stops containers, keeps downloaded Ollama model):
docker compose down

# Optional — also wipe saved run history:
docker volume rm site_studio_orchestrator_studio_state
```

---

## Quick Troubleshooting Reference

| Issue | Fix |
| --- | --- |
| `Ollama transport failed` (native Python) | Start `ollama serve` and confirm `OLLAMA_BASE_URL=http://127.0.0.1:11434`. |
| `Ollama transport failed` (Docker Compose) | Use `OLLAMA_BASE_URL=http://ollama:11434` (NOT `127.0.0.1`). |
| `HTTP 404` from Ollama | Run `ollama pull qwen2.5-coder:7b` (or `docker compose exec ollama ollama pull qwen2.5-coder:7b`). |
| `Ollama request timed out` | Set `OLLAMA_NUM_CTX=8192` and `MODEL_TIMEOUT_SECONDS=300` in `.env`. |
| `Port 8000 already in use` | Stop the other process or change `APP_PORT=8001` (or `"8080:8000"` in Docker). |
| `HTTP 401 Invalid or missing API key` | Click **Service API key** in the Studio sidebar and paste your `.env` `API_KEY`. |
| `HTTP 422 unsupported stack` | Prompt must target Vue.js 3 + FastAPI + PostgreSQL (avoid React/Next.js/Django/Flask). |
| `PowerShell cannot run Activate.ps1` | Run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
