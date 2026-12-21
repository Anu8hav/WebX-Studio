# Step-by-Step Testing & Live Preview Guide (No Docker Needed)

This guide explains **exactly how to test the headless AI orchestrator** right now (even though we removed the custom UI), **how your guide's SQLAlchemy + `httpx` live preview works**, and **where the live preview opens**.

---

## 1. Quick Check: Was Your Guide Right?

**Yes — all three points make sense for local development and demos:**

1. **No Docker required for local live preview:**
   Instead of spinning up a Docker container, our orchestrator can launch the generated FastAPI backend directly inside an isolated folder (`./state/previews/<run_id>/`) on a free local port (`127.0.0.1:<port>`).
2. **SQLAlchemy makes the generated database actually work:**
   The generated FastAPI backend uses **SQLAlchemy 2.x** with automatic table creation (`Base.metadata.create_all(bind=engine)`):
   - **Default (zero setup):** Creates a real SQLite database file at `./state/previews/<run_id>/data/app.db`. Data you submit in the preview **actually persists** across page refreshes and restarts.
   - **PostgreSQL mode:** Set `PREVIEW_DATABASE_URL=postgresql+psycopg://...` in `.env`, and the exact same SQLAlchemy code stores data in PostgreSQL instead.
3. **What `httpx` does in the live preview:**
   `httpx` does **not** render HTML/CSS (your browser does that). Instead, `httpx` powers two critical jobs inside the orchestrator:
   - **Health checker:** Waits until the generated FastAPI + SQLAlchemy backend responds `200 OK` on `/healthz`.
   - **Same-origin API proxy:** Forwards calls from `/v1/runs/{run_id}/preview/api/...` straight to the generated FastAPI server (`http://127.0.0.1:<port>/api/...`) so there are **zero CORS errors** and no extra ports to expose.

```
Your Browser
   │
   ├── GET  http://127.0.0.1:8001/v1/runs/{run_id}/preview
   │        (renders generated frontend/preview.html + live status bar)
   │
   └── POST http://127.0.0.1:8001/v1/runs/{run_id}/preview/api/v1/items
            │
            ▼  (httpx reverse proxy inside app/preview_runtime.py)
       Generated FastAPI Backend (http://127.0.0.1:81xx)
            │
            ▼  (SQLAlchemy 2.x ORM)
       Real Database: SQLite (app.db) OR PostgreSQL (if PREVIEW_DATABASE_URL set)
```

> **Safety reminder:** Running generated code directly on your computer without Docker is great for trusted local demos/capstone testing. For untrusted multi-user hosting, set `ENABLE_LOCAL_PREVIEW_RUNNER=false` and use Docker or Daytona sandboxing (as required in the official problem statement).

---

## 2. One-Time Setup & Starting the Orchestrator

Open a terminal inside the project folder:

```bash
# 1. Create and activate a Python 3.11+ virtual environment
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate

# 2. Install dependencies (now includes sqlalchemy and httpx)
pip install -r requirements.txt

# 3. Copy .env.example to .env and add your keys if needed
cp .env.example .env
# (Windows: copy .env.example .env)
```

Check these lines in `.env`:
```env
APP_PORT=8001
OLLAMA_BASE_URL=http://localhost:11434
LOCAL_MODEL=qwen2.5-coder:7b

# Optional: add your Gemini free-tier key for batched Codegen
GEMINI_API_KEY=

# Live preview without Docker (SQLAlchemy + httpx)
ENABLE_LOCAL_PREVIEW_RUNNER=true
# Leave blank for automatic local SQLite DB, OR paste your PostgreSQL URL:
PREVIEW_DATABASE_URL=
```

Start the orchestrator:
```bash
python run_local.py
```

You should see:
- API Base URL: `http://127.0.0.1:8001/`
- **Interactive Testing UI (Swagger):** `http://127.0.0.1:8001/docs`
- Health Check: `http://127.0.0.1:8001/healthz`

> **No custom frontend needed to test!** FastAPI's built-in `/docs` page gives you buttons for every endpoint (try it out → paste JSON → Execute).

---

## 3. Step-by-Step: Enter a Prompt → Preview → Save Real Data → Export

Open **`http://127.0.0.1:8001/docs`** in your browser and follow Steps 1–9 in order.

### Step 1 — Submit Your Prompt (`POST /v1/runs`)
1. Click **`POST /v1/runs`** → **Try it out**.
2. Set header **`Idempotency-Key`**: `demo-run-0001` (must be at least 8 characters; use a new key for each new run).
3. Paste this Request Body:
```json
{
  "project_id": "demo-project",
  "base_revision": "local",
  "prompt": "Build an expense tracker with title, amount, category, date, search filter, and summary totals.",
  "compliance_region": "auto"
}
```
   - `compliance_region` options: `"auto"`, `"india"` (DPDP Act 2023), `"europe"` (EU GDPR), `"both"`, or `"global"`.
   - **WCAG 2.1 AA accessibility is always compulsory** on every generated site regardless of region.
4. Click **Execute**.
5. Copy the **`run_id`** from the `202` response!

---

### Step 2 — Watch Status & Wait for Plan (`GET /v1/runs/{run_id}`)
1. Open **`GET /v1/runs/{run_id}`** → **Try it out**.
2. Paste your `run_id` and click **Execute** (repeat every few seconds).
3. Stop polling when `"status"` becomes **`"awaiting_plan"`**.
4. Read `state.plan` — you will see:
   - The pages, SQLAlchemy entities, and `/api/v1/...` routes
   - The 3 logical generation batches
   - `clarifying_questions` you can answer before code is written

*(Optional: watch real-time streaming logs at `http://127.0.0.1:8001/v1/runs/{run_id}/events` directly in your browser.)*

---

### Step 3 — Approve or Revise the Plan (Gate 1) (`POST /v1/runs/{run_id}/plan-approval`)
- **To approve and start code generation:**
```json
{
  "approved": true,
  "revise": false,
  "feedback": "Clean Light SaaS theme with clear category badges."
}
```
- **OR to request changes to the plan first:**
```json
{
  "approved": false,
  "revise": true,
  "feedback": "Add a payment_method field and monthly budget KPI card."
}
```
Click **Execute**. The agents now run:
**Codegen (batched + checkpointed) → Testing → Debugging (up to 2 repairs) → Code Quality**.

---

### Step 4 — Check Progress, Checkpoints & Traces
While or after Codegen runs, you can inspect:
- **`GET /v1/runs/{run_id}`** — poll until `"status"` is **`"awaiting_review"`**
- **`GET /v1/runs/{run_id}/checkpoint`** — shows which batches saved to `./checkpoints/<run_id>.json`
  *(If Gemini hits a daily quota limit, restart later and call `POST /v1/runs/{run_id}/resume` — it skips finished batches automatically!)*
- **`GET /v1/runs/{run_id}/traces`** — redacted timing/node trace spans (no secrets or prompts leaked)

---

### Step 5 — Start the No-Docker SQLAlchemy + `httpx` Live Preview (`POST /v1/runs/{run_id}/preview/start`)
Once `state.candidate` is generated (at `"awaiting_review"` or `"approved"`):
1. Click **`POST /v1/runs/{run_id}/preview/start`** → **Try it out**.
2. Paste your `run_id` and click **Execute**.
3. The orchestrator automatically:
   - Writes the generated files to `./state/previews/<run_id>/`
   - Starts the generated FastAPI backend on a free local port (`127.0.0.1:<port>`) with scrubbed env vars (no `GEMINI_API_KEY` passed!)
   - Connects **SQLAlchemy** to `./state/previews/<run_id>/data/app.db` (or your `PREVIEW_DATABASE_URL` PostgreSQL DB)
   - Runs `backend/seed.py` once (if present)
   - Polls `/healthz` using **`httpx`** until ready

Example response:
```json
{
  "run_id": "...",
  "status": "running",
  "port": 54321,
  "preview_url": "/v1/runs/.../preview",
  "proxy_api_base": "/v1/runs/.../preview/api",
  "database_mode": "sqlite",
  "database_target": "local-sqlite (app.db)",
  "health_status": "ok",
  "seeded": true
}
```

---

### Step 6 — Open the Live Preview & Test Real DB Persistence!

**Where the live preview lives:**
Open this URL in a new browser tab:
```
http://127.0.0.1:8001/v1/runs/<YOUR_RUN_ID>/preview
```
You will see:
- The generated app's HTML/CSS/JS UI rendered cleanly inside the browser.
- A status pill in the bottom-right corner confirming:
  **`Live DB Active (sqlite) · httpx proxy ready`** (or `postgresql`).

**How to prove real database input storage works through `httpx` + SQLAlchemy:**
1. Check the backend health through the `httpx` proxy:
   ```
   http://127.0.0.1:8001/v1/runs/<YOUR_RUN_ID>/preview/api/healthz
   ```
   Expected: `{"status": "ok"}`
2. Call a generated **GET** endpoint via Swagger or browser (replace `items` with the entity path from `state.plan.api_operations`, e.g. `expenses`):
   ```
   http://127.0.0.1:8001/v1/runs/<YOUR_RUN_ID>/preview/api/v1/expenses
   ```
3. Send a **POST** request using `curl` (or the `preview/api` route in `/docs`) to insert a real record:
   ```bash
   curl -X POST http://127.0.0.1:8001/v1/runs/<YOUR_RUN_ID>/preview/api/v1/expenses \
     -H "Content-Type: application/json" \
     -d '{"title":"Train ticket","amount":450,"category":"Travel"}'
   ```
4. Refresh the GET URL (or restart the preview with `stop` → `start`): **your record is still there**, because SQLAlchemy saved it to disk!
5. *(SQLite mode)* Check the actual database file created on your machine:
   ```
   ./state/previews/<YOUR_RUN_ID>/data/app.db
   ```
   You can open it with VS Code's SQLite viewer or `python -c "import sqlite3; c=sqlite3.connect('state/previews/<RUN_ID>/data/app.db'); print(c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall())"`.

---

### Step 7 — Approve or Request Fixes (Gate 2) (`POST /v1/runs/{run_id}/review`)
- **Approve:**
```json
{
  "approved": true,
  "request_changes": false,
  "feedback": ""
}
```
- **OR request targeted changes:**
```json
{
  "approved": false,
  "request_changes": true,
  "feedback": "Add a summary card showing total spend this month."
}
```

---

### Step 8 — Export the Approved App (`GET /v1/runs/{run_id}/export.zip`)
After approval, download your ZIP directly in the browser:
```
http://127.0.0.1:8001/v1/runs/<YOUR_RUN_ID>/export.zip
```
*(If a file changes after approval, export is locked via `X-Source-Hash` until re-approved.)*

---

### Step 9 — Stop the Preview When Done (`POST /v1/runs/{run_id}/preview/stop`)
Click **`POST /v1/runs/{run_id}/preview/stop`** in `/docs` to cleanly shut down the local preview backend process. (All running previews are also stopped automatically when you press `Ctrl+C` on `run_local.py`.)

---

## 4. How Your Frontend Team Will Embed This Later

Your frontend team does **not** need to touch the AI pipeline code at all. In their app (e.g., running on port `5173` or `8000`), they simply:
1. Call `POST /v1/runs` with the user's prompt.
2. Stream progress from `GET /v1/runs/{run_id}/events`.
3. Call `POST /v1/runs/{run_id}/preview/start`.
4. Render an `<iframe>` pointing directly to:
   ```html
   <iframe src="http://localhost:8001/v1/runs/{run_id}/preview" style="width:100%;height:700px;border:0;"></iframe>
   ```
5. Send any live form submissions from the previewed UI to `window.__SITE_STUDIO_PREVIEW__.apiBase` (`/v1/runs/{run_id}/preview/api/...`).

---

## 5. Quick Troubleshooting

| Problem | Fix |
| --- | --- |
| `No module named 'sqlalchemy'` | Run `pip install -r requirements.txt` inside your active `.venv`. |
| `Generated backend did not pass GET /healthz` | Read the `Logs:` tail in the error response (or open `./state/previews/<run_id>/preview.log`). Usually a syntax/import issue in generated `backend/app/main.py` — send a Gate 2 change request or check the debugger output. |
| Want PostgreSQL instead of SQLite | Set `PREVIEW_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/mydb` in `.env` and restart `run_local.py`. |
| `Local preview runner is disabled` | Set `ENABLE_LOCAL_PREVIEW_RUNNER=true` in `.env` (for trusted local dev only). |
| Ollama not reachable | Run `ollama serve` in another terminal and confirm `ollama pull qwen2.5-coder:7b`. |
| Gemini `429 RESOURCE_EXHAUSTED` | Built-in cooldown/backoff retries automatically, falls back to `gemini-3.5-flash-lite`, then local Ollama. Progress is saved in `./checkpoints/<run_id>.json`. |
