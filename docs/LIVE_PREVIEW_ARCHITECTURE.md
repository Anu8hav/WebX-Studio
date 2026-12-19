# Live Preview Architecture

Site Studio uses a **two-tier live preview architecture** designed to stay fast, safe, and portable across local laptops, AI Studio, and Azure Cloud.

## Why Not Run Generated Code Directly?
Executing arbitrary AI-generated `npm install`, `uvicorn`, or database commands inside the main API process creates severe security and stability risks:
- Malicious or buggy shell commands could read `.env` secrets or crash the orchestrator.
- Installing npm/pip packages on every prompt takes 30–120 seconds and consumes heavy RAM/CPU on laptops.

## Tier 1: Zero-Build Sandboxed Live Preview (Active Now)
Every generated candidate includes `frontend/preview.html` alongside the full Vue.js 3 + FastAPI + PostgreSQL project files:
- Self-contained HTML, CSS, and vanilla JS mirror of the Vue 3 interface.
- Real interactive CRUD state (create, edit, delete, search, category/status filters, breakdown chart, CSV export, inline validation).
- Rendered inside the Studio workspace via `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" srcdoc="...">`.
- **Crucial security boundary**: `allow-same-origin` is intentionally omitted. Untrusted generated JavaScript cannot read parent cookies, `localStorage`, DOM, or API keys.
- **Zero build latency**: Instant reload, Desktop (100%), Tablet (768px), and Mobile (390px) responsive viewport switching, fullscreen expand, and one-click `Save HTML`.

## Tier 2: Isolated Build & Database Runner (Production Upgrade)
When you deploy to Azure or a dedicated build server and want live compiled Vue 3 + FastAPI + PostgreSQL verification:
1. Submit the approved candidate ZIP from `GET /v1/runs/:runId/export.zip` to a separate worker service (never the orchestrator container).
2. Run each build inside a disposable container (**Azure Container Apps Jobs** or rootless Docker) with:
   - Outbound internet disabled (`--network=none` after dependency cache mount)
   - Strict CPU/memory limits (e.g. 1 vCPU, 1 GB RAM, 60s timeout)
   - Ephemeral PostgreSQL database per job
3. Run `npm run build` for `frontend/`, `pytest` for `backend/`, and optionally Playwright screenshot checks.
4. Stream the verified container URL or test report back to Site Studio before enabling production export certification.

## Fixed Stack Rationale
**Vue.js 3 (Vite) + FastAPI + PostgreSQL** is intentionally locked because:
- Vue 3 single-file components keep template, state, and styles co-located in one readable file — ideal for `qwen2.5-coder:7b`.
- FastAPI + Pydantic v2 enforces explicit typed validation with minimal boilerplate.
- PostgreSQL gives durable relational integrity, constraints, and native support on Azure (`Flexible Server`).
