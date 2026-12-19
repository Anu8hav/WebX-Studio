# Step-by-Step Workflow Walkthrough

This document traces the exact lifecycle of every run inside **Site Studio Orchestrator** — from entering a prompt to inspecting the live preview, downloading the ZIP, running it locally, and upgrading to Azure Cloud.

---

## Overview Pipeline

```text
[User Prompt]
     |
     v
1. Stack Policy Gate (app/policy.py) — rejects non-Vue/FastAPI/PostgreSQL (HTTP 422)
     |
     v
2. Supervisor Agent (app/graph.py -> prompts.SUPERVISOR)
     |
     v
3. Architecture Agent (app/graph.py -> prompts.ARCHITECT)
     |
     v
4. HUMAN GATE 1 — Plan Approval (LangGraph SQLite Interrupt)
     |-- Reject --> status: "rejected" (stops cleanly)
     |-- Approve (optional edited_plan) --> continues
     v
5. Code Generation Agent (prompts.GENERATOR)
   Emits 11 required starter files + frontend/preview.html + README.md
     |
     v
6. Testing Agent + Static Verification (app/verification.py)
   Checks paths, required files, allowlists, ast.parse syntax, Vue declaration
     |-- Failed & repair_count < MAX_REPAIRS --> 7. Debugging Agent --> back to step 6
     |-- Failed & repair budget exhausted --> status: "failed"
     v
8. Code Quality Agent (prompts.QUALITY)
     |-- Blocking finding & repair_count < MAX_REPAIRS --> 7. Debugging Agent --> back to step 6
     v
9. HUMAN GATE 2 — Live Preview & Candidate Review (LangGraph SQLite Interrupt)
     |-- User interacts with sandboxed Live Preview + inspects Code tab
     |-- User downloads ZIP anytime via "Download ZIP"
     |-- Approve --> status: "approved" (export_eligible stays False until isolated runner verifies)
     |-- Reject  --> status: "rejected"
```

---

## Stage-by-Stage Instructions

### Step 1: Enter Your Prompt
- Open `http://127.0.0.1:8000/` in your browser.
- Type what you want to build (at least 10 characters), or click one of the starter chips (`Product Catalog`, `Task Tracker`, `Expense Tracker`, `Feedback Board`, `Reading List`).
- Keep your prompt focused on features, fields, filters, and workflows. Avoid asking for React/Next.js/Django since the stack is fixed to **Vue 3 + FastAPI + PostgreSQL**.
- Click **Generate**.

**What happens behind the scenes:**
- The browser sends `POST /v1/runs` with a unique `Idempotency-Key` header.
- FastAPI validates the body with `RunRequest`, rejects unsupported frameworks with HTTP 422, stores the run in `state/orchestrator.sqlite3`, and starts the LangGraph background task.
- The UI opens an SSE stream at `GET /v1/runs/{run_id}/events?after=0` so every stage updates live.

---

### Step 2: Supervisor Agent
- Summarizes the requested product and flags only genuinely blocking questions.
- Progress heartbeats keep the UI active every 10 seconds while `qwen2.5-coder:7b` thinks.

---

### Step 3: Architecture Agent
- Produces a typed `ArchitectureContract` containing:
  - App title, summary, and audience
  - Pages / views
  - Database entities with field names, types, and validation rules
  - REST CRUD endpoints (`GET`, `POST`, `PUT`, `DELETE`, `/healthz`)
  - Testable acceptance checks
  - Assumptions

---

### Step 4: Human Gate 1 — Review & Approve the Plan
- LangGraph **pauses** execution and persists the checkpoint in `state/checkpoints.sqlite`.
- The UI switches to the **Plan & Checks** tab and displays the **Approve plan / Reject** card on the left.
- Verify the entities, fields, and endpoints match what you want.
- Click **Approve plan** (calls `POST /v1/runs/{run_id}/plan-approval`).

> API users can also pass an `edited_plan` JSON object in `POST /v1/runs/{run_id}/plan-approval` to adjust the contract before code generation starts.

---

### Step 5: Code Generation Agent
- Generates the complete Vue.js 3 + FastAPI + PostgreSQL starter project **plus** `frontend/preview.html`:
  - `frontend/package.json`
  - `frontend/index.html`
  - `frontend/vite.config.js`
  - `frontend/src/main.js`
  - `frontend/src/App.vue`
  - `frontend/preview.html` *(zero-build interactive live preview)*
  - `backend/requirements.txt`
  - `backend/app/main.py`
  - `backend/app/schemas.py`
  - `backend/migrations/README.md`
  - `backend/seed.py`
  - `backend/tests/test_api.py`
  - `README.md`
- Every emitted path and dependency manifest is immediately validated by `app/policy.py`.

---

### Step 6 & 7: Static Verification & Bounded Debugging Loop
- Generated code is treated as untrusted text and is **never executed** by the orchestrator.
- `app/verification.py` checks:
  1. `authorized_paths` — no traversal or credential files
  2. `required_files` — all 11 mandatory starter files exist
  3. `dependencies:frontend/package.json` — only `vue`, `vite`, `@vitejs/plugin-vue`
  4. `dependencies:backend/requirements.txt` — only approved FastAPI/SQLAlchemy/PostgreSQL/pytest packages
  5. `python_syntax` — real `ast.parse()` check on every `.py` file
  6. `vue_target` — `vue` is declared in `frontend/package.json`
- If any check fails and `repair_count < MAX_REPAIRS`, the **Debugging Agent** emits a minimal patch fixing only the failing files, and verification re-runs.

---

### Step 8: Code Quality Review
- The **Code Quality Agent** checks the candidate against the contract for broken wiring, missing validation, or exposed secrets (at most 3 concrete findings).
- Any `blocking` finding triggers the Debugging Agent if repair budget remains.

---

### Step 9: Human Gate 2 — Interact with Live Preview, Inspect Code & Export ZIP
- The UI automatically opens **Live Preview** showing `frontend/preview.html` inside `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer">`.
- Test your generated app live:
  - Create, edit, and delete records
  - Filter by category/status and search
  - Switch between **Desktop**, **Tablet (768px)**, and **Mobile (390px)** viewports
  - Click **Expand** for full-screen preview or **Save HTML** to download `preview.html`
- Switch to the **Code** tab to inspect every generated `.vue`, `.py`, `.md`, and `.json` file and copy any file to your clipboard.
- Click **Download ZIP** in the top bar (`GET /v1/runs/{run_id}/export.zip`) to download the full project archive.
- Click **Approve** or **Reject** to close the run (`POST /v1/runs/{run_id}/review`).

> Safety Note: Even after approval, `export_eligible` stays `false` in the database state because this orchestrator performs static verification only. Run the downloaded ZIP through an isolated build/test container before production deployment.

---

## Moving Forward to Production & Azure Cloud

1. **Test Locally First**: Run `python run_local.py` with `OLLAMA_BASE_URL=http://127.0.0.1:11434` and test all 5 tasks in the **Benchmark** tab.
2. **Add an Isolated Build Runner (Tier 2)**: Connect an ephemeral Docker worker (or Azure Container Apps Job) that pulls the ZIP, runs `npm run build`, `pytest`, and Playwright against a temporary PostgreSQL database with no outbound network access.
3. **Swap SQLite for PostgreSQL**: Replace `app/store.py` SQLite queries with PostgreSQL (`psycopg`) and move LangGraph checkpoints to Postgres when scaling beyond a single machine.
4. **Deploy to Azure**: Follow [`AZURE_DEPLOYMENT.md`](AZURE_DEPLOYMENT.md) to deploy via Docker to Azure Container Apps, Azure Container Registry, Key Vault, and PostgreSQL Flexible Server.
