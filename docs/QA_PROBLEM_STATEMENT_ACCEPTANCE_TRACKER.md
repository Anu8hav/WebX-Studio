# Site Studio — Problem Statement Acceptance Tracker (F01–F12 & Evaluation)

**Updated:** 22 December 2026  
**Statuses used:** `PASS` / `PARTIAL` / `FAIL` / `BLOCKED` / `NOT RUN` (never counting skipped/unit tests as full E2E pass).

## F01–F12 Functional Requirements

| ID | Requirement | Status | Evidence / Remaining Gap |
|---|---|---|---|
| **F01** | Create workspace/project & persist | **PARTIAL** | Backend/DB **PASS** on PG16 (`test_b05_b06_i03_db.py` 13/13: auth, bootstrap, idempotent/atomic create, isolation). UI still in-memory only and disconnected (`API-QA-001`, `CORS-QA-001`). |
| **F02** | Clarify intent | **PARTIAL** | AI orchestrator unit/adapter tests pass (`39/39` on `2af227c`). Live LLM clarification **BLOCKED** (no provider keys). |
| **F03** | Approve contract/plan | **PARTIAL** | Approval-gated orchestration (`2af227c`) + B03 plan revision concurrency (`4/4` on PG16) pass. Live E2E plan editing/approval **BLOCKED**. |
| **F04** | Generate linked files & security | **PARTIAL** | I02 DB proofs (`33/34` full-suite, `1/1` solo retest) + P0 delegation (`23/23` PG16) pass. Live AI file generation **BLOCKED**; `I02-REG-001` open. |
| **F05** | Build & preview | **PARTIAL** | `build-service` unit/contract (`39/39`) + live auth (`8/8`) pass. Real Daytona sandbox build/preview **BLOCKED** (`DAYTONA_API_KEY`, `BUILD_SERVICE_INTERNAL_KEY`). |
| **F06** | Code editor & conflict detection | **PARTIAL** | Stale revision & hash mismatch **PASS** on PG16. Browser file explorer defect **`FE-QA-001`** still open. |
| **F07** | Contextual code Q&A | **NOT RUN** | Requires live AI orchestration service and LLM key. |
| **F08** | Targeted optional-field change | **NOT RUN** | Requires live AI orchestration + generated app runtime. |
| **F09** | Accept/reject diffs | **PARTIAL** | Candidate create/commit, rollback-preserves-approved-source, and cancel revokes read/renew/resume **PASS** on PG16 (`23/23`). Live UI diff workflow **BLOCKED**. |
| **F10** | Diagnostics & max-2 repair loop | **PARTIAL** | Unit tests pass; live fault injection across 5 fault types **BLOCKED** (needs Daytona + LLM keys). |
| **F11** | History & restore | **PARTIAL** | B03/B05/B06/I03 PG16 tests pass. Full B02 restore/export **FAIL** (`B02-QA-001`: `--prefer-offline`). |
| **F12** | Approved verified ZIP export | **PARTIAL** | ZIP helper unit tests (`4/4`) + browser download verified. Clean generated-app install **FAIL** (`B02-QA-001`). |

## Product-Level Evaluation Categories

| Category | Target | Status | Reason |
|---|---|---|---|
| A. 5 generated apps | Catalog, Task, Feedback, Reading, Expense | **BLOCKED** | No LLM keys / Daytona key |
| B. AI model eval | 25 outcomes (5×5), ≤2 repairs | **BLOCKED** | No LLM keys |
| C. Generated-app CRUD | 25 outcomes, ≥22/25, HTTP 201/422/404 | **BLOCKED** | No generated apps / live AI |
| D. Follow-ups & protected edits | 5 follow-ups (≥4 ok), 5 protected edits | **BLOCKED** | No live AI |
| E. Generated-app responsive | 10 layouts (390px/1440px, ≥9/10) | **BLOCKED** | No generated apps; host preview 390/1440 PASS |
| F. Independent export | Clean unzip/install/migrate/5 checks | **FAIL / BLOCKED** | `B02-QA-001` blocks B02; generated apps blocked |
| G. Reliability | Idempotency, cancel, restart, stale save, 3 revs | **PARTIAL** | Idempotency, cancel, stale save, rollback **PASS** on PG16; worker restart/E2E pending |
| H. Fault recovery | 5 fault types, ≤2 repairs, controlled stop | **BLOCKED** | No live AI/Daytona |
| I. Performance | Median ≤180s preview; 19th edit ≤5s | **NOT RUN** | Requires live AI/preview/connected editor |
| J. LangSmith & monitoring | 5 traces + outage test | **BLOCKED** | No `LANGSMITH_API_KEY` |
| K. Cost & repair limits | Budget stop, cost/success | **BLOCKED** | No live LLM usage/pricing |
| L. Security & privacy | 12 denied ops, 0 unauth, trace secret scan | **PARTIAL** | DB RBAC/RLS/privacy/delegation **PASS** on PG16 + live 401 checks; trace scan & preview expiry live test **BLOCKED** |
