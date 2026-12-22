# API Endpoint Inventory

**Source:** Live `https://webx-studio-mvp-906106.centralindia.cloudapp.azure.com/api/workspace/openapi.json` (OpenAPI 3.1.0 — **35 operations**) + `backend/build-service` (`d6c5919` — internal).

## Workspace Service (Live at `/api/workspace`)

| Method | Endpoint | Auth | Status (22 Dec 2026) |
|---|---|---|---|
| GET | `/health` | Public | PASS (live 200) |
| GET | `/ready` | Public | PASS (live 200, `database: ok`) |
| POST | `/auth/register` | Public | Verified PG16 (`test_b05_b06_i03_db.py`); live write deferred |
| POST | `/auth/login` | Public | Live invalid body 422, wrong creds 401; PG16 round-trip PASS |
| GET | `/auth/me` | Bearer | Live guest 401, invalid token 401 |
| POST | `/auth/logout` | Bearer | Verified PG16 (`test_b05_b06_i03_db.py`) |
| GET | `/workspaces` | Bearer | Live guest 401 |
| POST | `/workspaces` | Bearer | Live guest 401 |
| GET | `/projects` | Bearer / Basic | Live guest 401; CORS `OPTIONS` 200 w/ `Idempotency-Key` |
| POST | `/projects` | Bearer | Live guest 401; PG16 idempotent/atomic PASS |
| GET | `/projects/{project_id}` | Bearer | PG16 membership isolation PASS |
| PATCH | `/projects/{project_id}` | Bearer | PG16 lifecycle PASS |
| POST | `/projects/{project_id}/reopen` | Bearer | PG16 lifecycle PASS |
| POST | `/projects/{project_id}/archive` | Bearer | Added in `d6c5919`; PG16 test pending Docker |
| GET | `/projects/{project_id}/source` | Bearer | Live guest 401 |
| POST | `/projects/{project_id}/source/batch` | Bearer | Added in `d6c5919`; PG16 test pending Docker |
| GET | `/projects/{project_id}/files` | Internal Key + Delegation | PG16 I02 proofs (`33/34` suite, `1/1` solo) |
| POST | `/projects/{project_id}/files/batch` | Internal Key + Delegation | PG16 I02 proofs |
| POST | `/projects/{project_id}/candidates` | Internal Key + Delegation | PG16 P0 delegation (`23/23`) |
| GET | `/projects/{project_id}/candidates/{candidate_id}` | Bearer | PG16 P0 delegation (`23/23`) |
| PATCH | `/projects/{project_id}/files` | Bearer | PG16 stale-revision/hash/commit (`23/23`) |
| POST | `/projects/{project_id}/runs` | Bearer | PG16 P0 delegation (`23/23`) |
| GET | `/projects/{project_id}/runs/{run_id}` | Bearer | PG16 P0 delegation (`23/23`) |
| GET | `/projects/{project_id}/runs/{run_id}/events` | Bearer | Added in `d6c5919` |
| POST | `/projects/{project_id}/runs/{run_id}/plan-approval` | Bearer | Added in `d6c5919` |
| POST | `/projects/{project_id}/runs/{run_id}/resume` | Bearer | PG16 P0 delegation (`23/23`) |
| POST | `/projects/{project_id}/runs/{run_id}/cancel` | Bearer | Added in `d6c5919` |
| POST | `/projects/{project_id}/runs/{run_id}/preview/start` | Bearer | Added in `d6c5919` |
| GET | `/projects/{project_id}/runs/{run_id}/preview/status` | Bearer | Added in `d6c5919` |
| GET | `/projects/{project_id}/runs/{run_id}/preview/url` | Bearer | Added in `d6c5919` |
| POST | `/projects/{project_id}/runs/{run_id}/preview/stop` | Bearer | Added in `d6c5919` |
| POST | `/internal/delegations/issue` | Internal Key | PG16 P0 delegation (`23/23`) |
| POST | `/internal/delegations/renew` | Internal Key | PG16 P0 delegation (`23/23`) |
| POST | `/internal/runs/{run_id}/state` | Internal Key | PG16 P0 delegation (`23/23`) |
| POST | `/internal/runs/{run_id}/commands/{command_id}/verify` | Internal Key | Added in `d6c5919` |

## Build Service (Internal Only — Not Publicly Routed)
`GET /health`, `GET /ready`, `POST /builds`, `GET /builds/operations/{operation_id}`, `POST /builds/operations/{operation_id}/cancel`, `POST /preview/start`, `GET /preview/status`, `GET /preview/url`, `POST /preview/stop` — **56/56 unit/contract tests PASS** (`d6c5919`).
