# Site Studio — Remaining Blockers

**Updated:** 22 December 2026

## 1. Missing External Credentials / Env Vars (all verified unset — values never inspected)
| Variable | Unlocks |
|---|---|
| `DAYTONA_API_KEY` | Real Daytona sandbox build, preview URL, expiration & revocation (Phase C) |
| `BUILD_SERVICE_INTERNAL_KEY` | Live authenticated HTTP calls between AI Orchestrator and `build-service` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `GOOGLE_API_KEY` / `QWEN_API_KEY` / `OLLAMA_HOST` | Live AI orchestration, 5-app eval, 25 CRUD, follow-ups, targeted edits, repair loop (Phase D) |
| `LANGSMITH_API_KEY` / `LANGCHAIN_API_KEY` | 5 live LangSmith traces, outage test, secret-leak scan |
| `NEXT_PUBLIC_PLATFORM_API_BASE_URL` | Frontend ↔ Backend live browser integration (also requires `CORS-QA-001` & `API-QA-001` fixes) |

## 2. Developer Fixes Required
1. **`I02-REG-001`** (High, flaky): investigate `RUNTIME_DATABASE_DSN is unavailable` inside `validate_persisted_delegation` during full-suite `RUN_I02_PROOF=1` execution (passed independently in `8.12s`).
2. **`B02-QA-001`** (Medium): remove `--prefer-offline` (or warm cache) in `test_b02_source_restore.py` line 280 for `vite@8.1.5`.
3. **`FE-QA-001`** (Medium): fix `#project-files` visibility at `1280×720` in `webx-app.css`.
4. **`SEC-QA-001`** (High, dep): upgrade/patch `dompurify <=3.4.18` via `monaco-editor` without breaking downgrade.
5. **`CORS-QA-001`** (High): add `Idempotency-Key` to `allow_headers` in `backend/workspace-service/app/main.py`.
6. **`API-QA-001`** (High): align frontend `ProjectSummary` (`contracts.ts`) with backend `ProjectResponse`.

## 3. Environment Note
- `docker.exe` lives at `C:\Users\admin\AppData\Local\Programs\DockerDesktop\resources\bin` (User PATH omits `\Programs\`). Prepend when running Docker CLI commands.
