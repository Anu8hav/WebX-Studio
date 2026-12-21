# Site Studio — Open Defects Register

**Updated:** 22 December 2026  
**Tested commit:** `e585818` (`origin/feat/backend-api`)

| ID | Severity | Status | Code Changed in `e585818`? | Details & Reproduction | Responsible Area |
|---|---|---|---|---|---|
| **`I02-REG-001`** | **High (flaky/regression)** | **OPEN** | New delegation check added in `service_auth.py:114` | Full suite `RUN_I02_PROOF=1 pytest tests/test_integration_contracts.py` failed on `test_membership_revocation_after_token_issuance_denied` (`DatabaseUnavailable: RUNTIME_DATABASE_DSN is unavailable`, 94.08s). **Independent retest PASSED in 8.12s (exit 0).** Indicates connection/load flake under full-suite execution. | Backend (`service_auth.py` / `delegation_service.py` / test fixture) |
| **`FE-QA-001`** | Medium | **OPEN** | No (`webx-app.css` unchanged) | Clicking `Files` removes `hidden` attr and sets `aria-expanded="true"`, yet Playwright still reports `#project-files` as `hidden` at `1280×720` (`@media (max-width: 1280px)` stacks columns). | Frontend (`webx-app.css`) |
| **`SEC-QA-001`** | High (dependency) | **OPEN** | No (`monaco-editor` still `^0.58.0`) | `npm audit --audit-level=moderate` reports 2 vulnerabilities (1 moderate, 1 high): `dompurify <=3.4.18` (`GHSA-qm7q-q8h9-jg8q`, `GHSA-hrxw-jjj6-2g2j`). No `--force` downgrade applied. | Frontend dependencies |
| **`CORS-QA-001`** | High (integration) | **OPEN** | Partial (`X-Internal-Service-Key`, `X-Delegation` added; `Idempotency-Key` still missing) | `OPTIONS /projects` with `POST` + `Idempotency-Key` returns **HTTP 400** (`allow-headers` omits `Idempotency-Key`). | Backend (`main.py` CORS) |
| **`API-QA-001`** | High (integration) | **OPEN** | No (`contracts.ts` unchanged) | Frontend `ProjectSummary` (`title`, `mode`, `updatedLabel`) does not match backend `ProjectResponse` DB columns (`name`, `framework`, `updated_at`, etc.). | Frontend + Backend contract alignment |
| **`B02-QA-001`** | Medium (test fixture) | **OPEN** | No (`test_b02_source_restore.py` / `source_fixture_b02.py` unchanged) | `RUN_B02_PROOF=1 pytest tests/test_b02_source_restore.py` fails at line 280 with `ETARGET No matching version found for vite@8.1.5`. **`vite@8.1.5` IS published on npm**; failure caused by `--prefer-offline` against stale cache. | Backend test fixture (`test_b02_source_restore.py`) |
| **`BE-WARN-001`** | Low (warning) | **OPEN** | No | `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`. | Backend test dependencies |
| **`BE-WARN-002`** | Low (warning) | **OPEN** | No | 6× `InsecureKeyLengthWarning` in `test_b05_b06_i03_unit.py` (10/16-byte HMAC test keys < 32 bytes). | Backend unit test fixtures |
