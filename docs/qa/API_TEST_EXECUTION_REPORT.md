# API Test Execution Report

**Date:** 22 December 2026  
**Target:** `https://webx-studio-mvp-906106.centralindia.cloudapp.azure.com/api/workspace`

## Live Non-Destructive API Checks (11/11 PASS)
| Check | Result |
|---|---|
| `GET /health` | **HTTP 200** `{"status":"ok","service":"workspace-service"}` |
| `GET /ready` | **HTTP 200** `{"status":"ok","database":"ok"}` |
| `GET /openapi.json` | **HTTP 200** (OpenAPI 3.1.0, 35 operations) |
| Guest `GET /projects` | **HTTP 401** |
| Guest `GET /workspaces` | **HTTP 401** |
| Guest `GET /auth/me` | **HTTP 401** |
| Invalid Bearer `GET /auth/me` | **HTTP 401** |
| Guest `POST /projects` | **HTTP 401** |
| Guest `POST /workspaces` | **HTTP 401** |
| Guest `GET /projects/0000.../source` | **HTTP 401** |
| Invalid login body `{}` | **HTTP 422** |
| Wrong credentials login | **HTTP 401** |
| CORS `OPTIONS /projects` (`POST` + `Idempotency-Key`) | **HTTP 200** (`allow-headers` includes `Idempotency-Key`) |
| Unknown route `GET /does-not-exist` | **HTTP 404** |

## Live Playwright Browser Check (12s, EXIT 0)
- Title: `WebX Studio`
- Overflow: `390×844` false, `768×1024` false, `1280×720` false, `1440×900` false
- Navigation: `Templates`, `Documentation`, `Help & Support`, `Home` — all OK
- Auth UI: `Login=true`, `SignUp=true`
- Console errors: `0` | Page errors: `0` | Failed network requests: `0`
- Screenshots: `docs/qa/live-evidence/live-home-1440.png`, `live-home-390.png`, `live-login-dialog.png`

## Pending Write-Path Live Tests
Multi-user live registration (`User A` / `User B`) and CRUD writes on the public Azure URL were **not** executed to avoid creating unapproved accounts/data on the shared deployment. Equivalent multi-user auth, isolation, delegation, and lifecycle proofs **passed on disposable PG16** (`test_b05_b06_i03_db.py`: 13/13; `test_p0_delegation.py`: 23/23; `test_projects_db.py`: 6/6; `test_b03_database.py`: 4/4).


---

## Update — Local Disposable PG16 Multi-User API & Latency Suite (`d6c5919`)

Script: `docs/qa/qa_multiuser_api_suite.py` (disposable `postgres:16`, migrations `0001`–`0011`, removed automatically).
- **Result: 27/27 PASS, 0 failed (exit 0, 31s).**
- **Auth:** Register A/B (200), duplicate register (409), invalid email (422), missing login fields (422), invalid password (401), login A/B (200), `/auth/me` (200), guest/invalid token `/auth/me` (401), logout (200).
- **CRUD & Idempotency:** Create WS A/B (200), create Project A/B (200), `Idempotency-Key` replay returns same ID (200), GET own (200), PATCH own (200), archive own (200), reopen own (200).
- **Cross-user isolation (A ↔ B):** B→A GET/PATCH/archive/source and A→B GET/PATCH all returned **HTTP 404** (zero leakage).
- **Exploratory local latency (20 sequential `GET /projects/{id}`):** `min=100.8ms`, `median=246.7ms`, `19th=256.5ms`, `max=274.0ms`. *(Exploratory local baseline only — not a production load test or AI preview benchmark.)*
- **`B02-QA-001` online install verification:** `vite@8.1.5` + `@vitejs/plugin-vue@6.1.2` + `vue@3.5.48` installed cleanly (**35 packages in 13s, exit 0**) without `--prefer-offline`.
- **`SEC-QA-001` re-verified on `d6c5919`:** `npm audit --audit-level=moderate` → 2 vulnerabilities (1 moderate, 1 high), `dompurify <=3.4.18` (`GHSA-qm7q-q8h9-jg8q`, `GHSA-hrxw-jjj6-2g2j`) via `monaco-editor >=0.54.0-dev-20250909`.
