# Deployed API Discovery

**Date:** 22 December 2026  
**Deployed URL:** `https://webx-studio-mvp-906106.centralindia.cloudapp.azure.com/`

## Discovered Routing
| Path | HTTP | Content-Type / Response | Notes |
|---|---:|---|---|
| `/` | 200 | `text/html; charset=utf-8` (24,965 bytes) | Next.js frontend (`WebX Studio`) |
| `/health`, `/ready`, `/openapi.json` | 404 | — | Not exposed at root domain |
| `/api/workspace/health` | 200 | `{"status":"ok","service":"workspace-service"}` | Public liveness |
| `/api/workspace/ready` | 200 | `{"status":"ok","database":"ok"}` | Connected to live DB |
| `/api/workspace/openapi.json` | 200 | OpenAPI `3.1.0` (`Site Studio Workspace Service`) | **35 live operations** |
| `/api/workspace/projects` | 401 | Unauthorized (guest) | Auth enforced |
| `/api/build/health`, `/api/ai/health` | 404 | — | Build/AI services are internal, not publicly routed |

## Architecture Finding
- Frontend calls the **same domain** under base path `/api/workspace` (matches `frontend/src/lib/api/workspace.ts` default `process.env.NEXT_PUBLIC_PLATFORM_API_BASE_URL || "/api/workspace"`).
- Authentication uses FastAPI's own Bearer JWT endpoints (`/auth/register`, `/auth/login`, `/auth/me`, `/auth/logout`), **not** Clerk or an external IdP.
- `build-service` and `ai-orchestration` remain internal-only behind `workspace-service`.
