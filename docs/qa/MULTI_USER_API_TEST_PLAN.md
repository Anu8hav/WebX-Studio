# Multi-User API Test Plan

## Auth Mechanism
FastAPI self-hosted authentication (`/auth/register`, `/auth/login`, `/auth/me`, `/auth/logout`) returning HS256 Bearer tokens (`expires_in`, `user`), backed by PostgreSQL `app.auth_lookup` and bcrypt.

## Identities
- **User A:** normal member/owner (workspace A)
- **User B:** separate normal member/owner (workspace B)
- **Guest:** unauthenticated client
- **Admin:** platform-admin plane (`app.is_platform_admin='true'` — tested at DB RLS layer; no public admin signup endpoint)

## Coverage Status
| Scenario | Local PG16 Evidence (`e585818`) | Live Azure Status |
|---|---|---|
| Guest denied on protected routes | PASS (`401`) | **PASS (7/7 routes → 401)** |
| Invalid Bearer token denied | PASS (`401`) | **PASS (`401`)** |
| Invalid login payload / wrong creds | PASS (`422` / `401`) | **PASS (`422` / `401`)** |
| User A/B register, login, me, logout | **PASS** (`test_b05_b06_i03_db.py`) | Deferred (needs QA-approved disposable live accounts) |
| Rate limiting & inactive user denial | **PASS** (`test_b05_b06_i03_db.py`) | Not run live (avoid lockout/noise) |
| Cross-workspace isolation (User B → User A) | **PASS** (`test_b05_b06_i03_db.py`, `test_p0_delegation.py` 23/23) | Deferred (needs disposable live accounts) |
| Idempotent project create & stale revision | **PASS** (`test_b05_b06_i03_db.py`, `test_p0_delegation.py`) | CORS `Idempotency-Key` **PASS (live 200)** |
