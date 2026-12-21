# Docker Setup & Live Preview Guide (End-to-End)

This guide walks you through **everything** from installing Docker to connecting the Python FastAPI orchestrator, local Ollama (`qwen2.5-coder:7b`), and **both tiers of Live Preview** (instant browser preview + full isolated Docker Vue 3 / FastAPI / PostgreSQL preview).

---

## 1. Architecture Overview (How Everything Connects)

```text
                        ┌────────────────────────────────────┐
                        │  Your Browser (localhost:8000)     │
                        │  - Prompt + 6-Agent Pipeline       │
                        │  - Code Explorer + ZIP Download    │
                        │  - Tier 1 Live Preview Iframe      │
                        │    (sandbox="allow-scripts")       │
                        └─────────────────┬──────────────────┘
                                          │ HTTP / SSE
                        ┌─────────────────▼──────────────────┐
                        │  Docker: site-studio-orchestrator  │
                        │  Python 3.11 + FastAPI + LangGraph │
                        │  Port 8000 · SQLite volume (/data) │
                        └─────────────────┬──────────────────┘
                                          │ http://ollama:11434/api/chat
                        ┌─────────────────▼──────────────────┐
                        │  Docker: site-studio-ollama        │
                        │  Model: qwen2.5-coder:7b           │
                        │  Port 11434 · Model volume         │
                        └────────────────────────────────────┘

Optional Tier 2 (Full-Stack Live Preview of an Exported App):
┌──────────────────────────────────────────────────────────────────────┐
│  docker-compose.preview.yml (isolated disposable stack)              │
│  ┌──────────────────┐   /api proxy   ┌──────────────┐   SQL   ┌────┐ │
│  │ frontend (Vue 3) │ ─────────────► │ backend      │ ──────► │ db │ │
│  │ 127.0.0.1:5173   │                │ (FastAPI)    │         │PG16│ │
│  └──────────────────┘                └──────────────┘         └────┘ │
└──────────────────────────────────────────────────────────────────────┘
```

### Which Preview Tier Should I Use?
| Feature | Tier 1: Sandboxed `preview.html` | Tier 2: Full Docker Stack (`docker-compose.preview.yml`) |
| --- | --- | --- |
| **Speed** | Instant (0 seconds) | ~30–60s first build |
| **Built into Studio UI?** | Yes — loads automatically in Live Preview tab | No — runs in separate isolated containers |
| **Uses real PostgreSQL?** | No (in-browser state + seed data) | Yes (PostgreSQL 16 container) |
| **Safe for untrusted code?** | Yes (`sandbox="allow-scripts"`, no `allow-same-origin`) | Yes (isolated containers, memory/CPU caps) |
| **Best for** | Reviewing layout, UX, filters, and forms immediately | Final end-to-end verification before deployment |

---

## 2. Install Docker

### Windows (Recommended: Docker Desktop + WSL2)
1. Open PowerShell as Administrator and run:
   ```powershell
   wsl --install
   ```
   Restart your computer if prompted.
2. Download and install **Docker Desktop for Windows** from `https://www.docker.com/products/docker-desktop/`.
3. Open **Docker Desktop**, go to **Settings → General**, and verify **Use the WSL 2 based engine** is checked.
4. Confirm Docker works in PowerShell:
   ```powershell
   docker --version
   docker compose version
   ```

### macOS
1. Install **Docker Desktop for Mac** (Apple Silicon or Intel) from Docker's official site.
2. Launch Docker Desktop and wait until the whale icon shows running.
3. Verify in Terminal:
   ```bash
   docker --version
   docker compose version
   ```

### Linux (Ubuntu / Debian)
```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Log out and log back in, then verify:
docker --version
docker compose version
```

---

## 3. Prepare Project Files & `.env`

After downloading and unzipping the project folder:

```bash
cd Site_Studio_Orchestrator
ls
```

Verify you have these Docker files at the root:
- `Dockerfile` — Builds the Python 3.11 FastAPI + LangGraph orchestrator (runs as non-root user `studio` on port `8000`).
- `docker-compose.yml` — Starts **both** `ollama` and `orchestrator`, connects them on a private Docker network, and persists models + SQLite run state in named volumes.
- `docker-compose.preview.yml` — Template for launching an extracted generated app (Vue 3 + FastAPI + PostgreSQL 16) in isolated containers.
- `.env.example` — Environment template.

Create your `.env` file:
- **Windows (PowerShell)**: `Copy-Item .env.example .env`
- **macOS / Linux**: `cp .env.example .env`

Edit `.env` for Docker Compose:
```env
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
API_KEY=

# IMPORTANT: Inside Docker Compose use "ollama" (service name), NOT "127.0.0.1"!
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_THINK=false
OLLAMA_NUM_CTX=16384
MODEL_TIMEOUT_SECONDS=180

MAX_REPAIRS=1
MAX_RUNS_PER_PROCESS=4
MAX_RUN_DURATION_SECONDS=900
```

> **Optional NVIDIA GPU acceleration**: If you have an NVIDIA GPU, install the NVIDIA Container Toolkit and uncomment the `deploy.resources.reservations.devices` block inside `docker-compose.yml`. On CPU-only laptops, leave it commented and set `MODEL_TIMEOUT_SECONDS=300` and `OLLAMA_NUM_CTX=8192`.

> **Already running Ollama directly on Windows/macOS (not in Docker)?** Set `OLLAMA_BASE_URL=http://host.docker.internal:11434` in `.env` and start only the orchestrator with `docker compose up --build orchestrator`.

---

## 4. Build & Start Site Studio with Docker Compose

From the project root:

```bash
# Build the Python image and start both containers in the background
docker compose up --build -d

# Check container status
docker compose ps
```

Now pull **`qwen2.5-coder:7b`** into the Ollama container (only needed once — saved in the `ollama_data` Docker volume):

```bash
docker compose exec ollama ollama pull qwen2.5-coder:7b

# Verify the model is listed
docker compose exec ollama ollama list
```

Verify both services are healthy and connected:

```bash
# 1. Check Ollama
curl http://127.0.0.1:11434/api/tags

# 2. Check Site Studio Orchestrator
curl http://127.0.0.1:8000/healthz
```

Expected response from `/healthz`:
```json
{
  "status": "ok",
  "stack": "vue-fastapi-postgres",
  "model_mode": "ollama",
  "model_name": "qwen2.5-coder:7b",
  "api_key_required": false
}
```

Watch live container logs anytime:
```bash
docker compose logs -f orchestrator
```

---

## 5. Get Your Live Preview — Tier 1 (Instant Inside Studio UI)

1. Open **`http://127.0.0.1:8000/`** in your browser.
2. Confirm the status label beside the prompt box says **`Ollama live`** (if `OLLAMA_BASE_URL` is blank it says `Preview adapter`).
3. Type your website prompt (or click a starter button like `Product Catalog` or `Expense Tracker`) and click **Generate**.
4. Watch the 6-agent pipeline advance in real time:
   - `01 Supervisor` → scopes the request
   - `02 Architecture` → designs entities, pages, API routes, and checks
5. **Human Gate 1**: Review the plan in **Plan & Checks** and click **Approve plan**.
6. `03 Code generation` emits all 11 required starter files **plus** `frontend/preview.html`.
7. `04 Testing` runs real Python `ast.parse()` static checks + allowlists (if anything fails, `05 Debugging` repairs it automatically up to `MAX_REPAIRS`).
8. `06 Code quality` reviews for blockers.
9. **Human Gate 2**: The **Live Preview** tab opens automatically showing your interactive web app inside `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer">`:
   - Add, edit, delete, filter, and search records live.
   - Switch between **Desktop**, **Tablet (768px)**, and **Mobile (390px)** widths.
   - Click **Expand** for full-screen preview, **Reload** to reset state, or **Save HTML** to download `preview.html`.
10. Switch to **Code** to browse/copy every generated file, then click **Download ZIP** in the top bar.

### Why Tier 1 Is Safe
- `sandbox="allow-scripts"` intentionally **omits** `allow-same-origin`.
- Generated JavaScript inside the preview cannot read parent cookies, `localStorage`, DOM, or API keys.
- `frontend/preview.html` has zero external CDN dependencies and works offline.

---

## 6. Get Your Full-Stack Live Preview — Tier 2 (Real Vue 3 + FastAPI + PostgreSQL in Docker)

When you want to run the **actual** generated Vue 3 frontend, FastAPI backend, and PostgreSQL 16 database (not just `preview.html`):

1. Click **Download ZIP** in Site Studio after code generation finishes.
2. Extract the ZIP into a clean folder:
   ```bash
   unzip atelier-catalog.zip -d ./preview-run
   ```
3. Copy `docker-compose.preview.yml` from the Site Studio root into `./preview-run`:
   - **Windows (PowerShell)**: `Copy-Item docker-compose.preview.yml .\preview-run\`
   - **macOS / Linux**: `cp docker-compose.preview.yml ./preview-run/`
4. Verify `./preview-run/frontend/vite.config.js` reads the proxy target from env (update the `proxy` target line if needed so Docker forwards `/api` to `http://backend:8000`):
   ```js
   proxy: {
     "/api": process.env.VITE_API_PROXY || "http://127.0.0.1:8000",
   }
   ```
5. Start the isolated preview stack:
   ```bash
   cd ./preview-run
   docker compose -f docker-compose.preview.yml up --build
   ```
   Wait until you see:
   - `db` is healthy (`postgres:16-alpine`)
   - `backend` finished `python seed.py` and `Uvicorn running on http://0.0.0.0:8000`
   - `frontend` shows `VITE ready ... http://0.0.0.0:5173`
6. Open **`http://127.0.0.1:5173/`** in your browser! Every button now saves real rows into PostgreSQL 16.
7. Verify persistence after restart:
   - Create a record in the UI.
   - Restart the backend container: `docker compose -f docker-compose.preview.yml restart backend`
   - Refresh `http://127.0.0.1:5173/` — your record is still there!
8. Clean teardown when finished (removes containers AND temporary database volume):
   ```bash
   docker compose -f docker-compose.preview.yml down -v
   ```

> **Offline Hardening for Tier 2**: Once you have built images with cached npm/Python wheels locally, you can remove `preview_edge` from `backend` so generated code executes with **zero outbound internet access**, strict CPU/RAM quotas, and automatic teardown after timeout.

---

## 7. Useful Docker Commands Cheat Sheet

| Task | Command |
| --- | --- |
| Start everything in background | `docker compose up --build -d` |
| Stop everything (keep DB & Ollama model) | `docker compose down` |
| Stop and wipe run history (keep Ollama model) | `docker compose down && docker volume rm site_studio_orchestrator_studio_state` |
| View live logs | `docker compose logs -f orchestrator` |
| Pull or update model | `docker compose exec ollama ollama pull qwen2.5-coder:7b` |
| Run Python tests inside container | `docker compose exec orchestrator python -m unittest discover -s tests -v` |
| Tear down a Tier 2 preview completely | `docker compose -f docker-compose.preview.yml down -v` |

---

## 8. Troubleshooting

- **`Cannot connect to the Docker daemon`**: Open Docker Desktop and wait until it finishes starting.
- **`Ollama transport failed` inside Docker**: Make sure `.env` uses `OLLAMA_BASE_URL=http://ollama:11434` (NOT `http://127.0.0.1:11434`). Inside a container, `127.0.0.1` points to the container itself, not Ollama.
- **`HTTP 404 model not found`**: Run `docker compose exec ollama ollama pull qwen2.5-coder:7b`.
- **`Port 8000 is already allocated`**: Stop your local `python run_local.py` process first, or change `"8000:8000"` in `docker-compose.yml` to `"8080:8000"`.
- **`Port 5173 is already allocated` (Tier 2)**: Stop any running Vite server, or change `"127.0.0.1:5173:5173"` in `docker-compose.preview.yml` to `"127.0.0.1:5174:5173"`.
- **Blank Live Preview iframe (Tier 1)**: Check the **Plan & Checks** tab to verify `frontend/preview.html` is in the generated files list, and click **Reload**.
- **Slow generation on laptop CPU**: Lower `OLLAMA_NUM_CTX=8192` and raise `MODEL_TIMEOUT_SECONDS=300` in `.env`, then restart with `docker compose up -d`.
- **Tier 2 backend fails connecting to DB**: Ensure `db` passed its healthcheck (`docker compose -f docker-compose.preview.yml ps`) and `DATABASE_URL` uses host `db`, not `localhost`.
