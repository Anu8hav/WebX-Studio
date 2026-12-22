# Problem Statement Test-Case Matrix

**Updated:** 22 December 2026  
**Note:** Source PDF `Team-3-Site-Studio_copy.pdf` is outside this repository. Requirements below mirror the complete F01–F12 and product-level evaluation specification preserved in the QA handover.

| Test Case ID | Req ID | Feature | Scenario | Expected Result | Actual Result | Status | Evidence / Blocker |
|---|---|---|---|---|---|---|---|
| TC-F01-01 | F01 | Create workspace | Auth, bootstrap, idempotent/atomic create, reload persist | Project/prompt/revision persist | Backend/DB 13/13 PASS on PG16 (`e585818`); UI wired in `d6c5919` (`workspace.ts`); live UI-to-DB E2E pending | PARTIAL | `test_b05_b06_i03_db.py`; Docker stopped on current boot |
| TC-F02-01 | F02 | Clarify intent | Identify audience, pages, records, actions, validation, mock vs live | Clarifying questions & simulated-data label | **Live Gemini Supervisor HTTP 200 (15.59s)** executed on Task List prompt; full clarification UX pending | PARTIAL | `Site-Studio-qa-final-ai` (`74ef29e`) |
| TC-F03-01 | F03 | Approve contract | Edit field updates form, validation, schema, tests | Contract approval gated & reflected | **Live Gemini Architect HTTP 200 (12.78s)** produced `'Task List Journal'` plan with Gate 1 interrupt & resume (`28.48s`) + B03 PG16 4/4 | PARTIAL | Live edit-propagation pending |
| TC-F04-01 | F04 | Generate linked files | Frontend/API/migration/tests/seed + path/dep security | Valid linked files, unsafe paths rejected | I02 DB proofs (`33/34` suite, `1/1` solo) + P0 delegation (`23/23` PG16) pass; live gen blocked | PARTIAL | `I02-REG-001` flaky; missing LLM keys |
| TC-F05-01 | F05 | Build & preview | Candidate build, fresh migration, health, responsive preview, persistence | Working preview; last app preserved on fail | `build-service` **56/56 PASS** (`d6c5919`) + live auth 8/8 PASS; live Daytona blocked | PARTIAL | Missing `DAYTONA_API_KEY` |
| TC-F06-01 | F06 | Code editor | Open, edit, save, dirty-tab, stale-save conflict | Edits saved; conflicts rejected | Stale revision & hash mismatch PASS on PG16; `FE-QA-001` open at `1280×720` | PARTIAL | `FE-QA-001` |
| TC-F07-01 | F07 | Contextual code Q&A | File/line-aware question without patch/build | Accurate answer, no patch/build | Not executed | NOT TESTED | Needs live LLM |
| TC-F08-01 | F08 | Targeted change | Add optional field across UI/API/schema/tests | Old records & edits preserved | Not executed | NOT TESTED | Needs live LLM + runtime |
| TC-F09-01 | F09 | Accept/reject diffs | Reject leaves source unchanged; accept rebuilds | Atomic accept/reject | Candidate commit, rollback & cancel (`23/23` PG16) pass; live UI diff blocked | PARTIAL | Needs live LLM/Daytona |
| TC-F10-01 | F10 | Failure & repair | 5 fault types, max 2 repairs, controlled stop | ≥4 recovered in ≤2 attempts; safe stop | Unit tests pass; live fault injection blocked | BLOCKED | Needs LLM + Daytona |
| TC-F11-01 | F11 | History & restore | Multiple revisions, restore creates new revision | Later revisions retained; compatible | B03/B05/B06/I03 PG16 pass; B02 restore fails (`B02-QA-001`) | PARTIAL | `B02-QA-001` (`--prefer-offline`) |
| TC-F12-01 | F12 | Verified export | Clean unzip, install, migrate, start, 5 checks | Independent app runs with no secrets | ZIP helper 4/4 + browser download PASS; B02 install fails (`B02-QA-001`) | PARTIAL | `B02-QA-001` |
| TC-EVAL-01 | Eval | 5-app benchmark | Catalog, Task, Feedback, Reading, Expense × 5 checks | Baseline + final ≤2 repairs | Deterministic demo mode exists (`test_demo.py`); live 25 outcomes blocked | BLOCKED | Missing LLM keys |
| TC-CRUD-01 | CRUD | 5-app CRUD | Create/Read/Update/Delete/Invalid × 5 apps | ≥22/25, HTTP 201/422/404, restart persist | Platform multi-user CRUD **27/27 PASS** on PG16 (`qa_multiuser_api_suite.py`) + Demo QuickNotes API **1/1 PASS**; 25 AI-generated-app outcomes blocked | PARTIAL | Needs live LLM + Daytona |
| TC-RESP-01 | UI | Responsive 10 layouts | 5 generated apps at 390px & 1440px | ≥9/10 usable | Host live Azure 4 viewports **PASS**; generated-app 10 layouts blocked | BLOCKED | Needs live generated apps |
| TC-PERF-01 | Perf | Timing targets | Median preview ≤180s; 19th of 20 edits ≤5s | Targets met | Exploratory 20 local API GETs: median `246.7ms`, 19th `256.5ms`; official AI preview & UI edit timings NOT TESTED | PARTIAL | Needs live AI + preview |
| TC-OBS-01 | Obs | LangSmith & cost | 5 traces, outage behavior, repair budget | Complete traces, no secret leak | Offline tracing tests pass; live 5 traces blocked | BLOCKED | Missing `LANGSMITH_API_KEY` |
| TC-SEC-01 | Sec | Isolation & privacy | 12 denied ops, RBAC/RLS, secret scan, preview expiry | 0 unauthorized successes | PG16 RBAC/RLS/delegation (`23/23`) + multi-user A↔B (`6/6` HTTP 404) + live Azure (`14/14`, `CORS-QA-001` HTTP 200) **PASS**; trace scan & live expiry blocked | PARTIAL | Missing `DAYTONA_API_KEY` / `LANGSMITH_API_KEY` |

## Totals (18 Master Test Cases)
- **PASSED:** 0
- **PARTIAL:** 12 (`F01, F02, F03, F04, F05, F06, F09, F11, F12, TC-CRUD-01, TC-PERF-01, TC-SEC-01`)
- **BLOCKED:** 4 (`F10, TC-EVAL-01, TC-RESP-01, TC-OBS-01`)
- **NOT TESTED:** 2 (`F07, F08`)
- **FAILED / SKIPPED / N/A:** 0 (individual defects tracked in `docs/QA_OPEN_DEFECTS.md`)
- **Overall status:** Component, DB (`0001`–`0011`), multi-user API isolation (`27/27`), and non-destructive live Azure QA are complete; **end-to-end AI generation/preview acceptance remains pending** external credentials and remaining open defects.
