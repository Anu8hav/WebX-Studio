# Site Studio

## QA & Testing Summary

Quality assurance for Site Studio / webXstudio is maintained on the `qa/frontend-and-database-testing` branch without modifying application implementation.

- **Frontend (`934a0e8` baseline):** `npm ci`, ESLint, TypeScript, production build, and ZIP export helper tests (4/4) passed. Playwright smoke suite passed 9/9; acceptance/retest suite passed 3/4 with open defect `FE-QA-001` (`#project-files` hidden at `1280×720`) and open dependency advisory `SEC-QA-001` (`dompurify` via `monaco-editor`).
- **Backend (`e585818`):** 72/72 unit tests passed; `build-service` (`4a30425`) 39/39 unit/contract tests and 8/8 live auth checks passed. Open integration items: `CORS-QA-001` (missing `Idempotency-Key` header) and `API-QA-001` (`ProjectSummary` vs `ProjectResponse`).
- **PostgreSQL `16.16` (Docker, `d6c5919`):** Acceptance runner passed all migrations `0001`–`0011`, SQL suites `0002`–`0008`, 5-connection TCP isolation, and `0007`→`0008` upgrade. All **72/72 previously skipped** `workspace-service` PG16 tests passed (`test_final_integration.py` 6/6, `test_project_archive.py` 3/3, `test_p0_delegation.py` 23/23, `test_projects_db.py` 6/6, `test_b03_database.py` 4/4, `test_b05_b06_i03_db.py` 13/13, `test_integration_contracts.py` 34/34 — `I02-REG-001` passed full suite + 2/2 solo). Open fixture item: `B02-QA-001` (`--prefer-offline` `ETARGET` on `vite@8.1.5`).
- **Live Azure Deployment:** Frontend (`WebX Studio`) + `/api/workspace/*` (35 OpenAPI ops, `/health` & `/ready` 200, `CORS-QA-001` verified fixed HTTP 200, guest/invalid-token 401, Playwright 0 errors across 4 viewports).
- **AI Orchestration (`2af227c`) & Build Service (`4a30425`):** 39/39 AI unit/adapter tests and 39/39 build-service unit/contract tests passed. Live Daytona, LLM, and LangSmith evaluations remain blocked on external credentials.

### QA Documentation

- [Final QA Execution Report](docs/QA_FINAL_EXECUTION_REPORT.md)
- [Open Defects Register](docs/QA_OPEN_DEFECTS.md)
- [Problem Statement Acceptance Tracker (F01–F12)](docs/QA_PROBLEM_STATEMENT_ACCEPTANCE_TRACKER.md)
- [Problem Statement Detailed Test Cases](docs/qa/PROBLEM_STATEMENT_TEST_CASES.md)
- [Teammate Change Review (22 Dec 2026)](docs/qa/TEAMMATE_CHANGE_REVIEW.md)
- [Teammate Update History](docs/QA_TEAMMATE_UPDATE_HISTORY.md)
- [Remaining Blockers](docs/QA_REMAINING_BLOCKERS.md)
- [Previous QA Handoff (21 Dec 2026)](docs/QA_FINAL_HANDOFF.md)
