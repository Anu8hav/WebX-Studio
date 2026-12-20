# DATABASE_CONTEXT.md

Status: VERIFIED (static inspection) + VERIFIED runtime acceptance on disposable PostgreSQL 16.16 (`python backend/db/tests/run_acceptance.py`, 2026-12-21). No DB/schema/test/frontend/backend/permission files changed; this is the only new file.

## 1. What this DB is

- **VERIFIED:** PostgreSQL schema artifacts for Site Studio backend DB, under `backend/db/`. Original `backend/db/schema.sql` is preserved as historical reference; effective DB is `0001` baseline plus `0002`-`0005` migrations. (`backend/db/README.md:1-13`, `backend/db/schema.sql:1-25`, `backend/db/migrations/0001_baseline.sql:1-25`)
- **VERIFIED:** Schemas: `build`, `orchestration`, `privacy`, `workspace`. (`backend/db/migrations/0001_baseline.sql:31-52`, `backend/db/schema.sql:26-58`)
- **VERIFIED:** Intended domains: workspace/account ownership/membership, project/file revisions, agent runs/events, builds/diagnostics/schema migrations, privacy consent/requests/deletion jobs/audit/processors. (`backend/db/migrations/0001_baseline.sql:63-389`)
- **NOT IMPLEMENTED:** No FastAPI/backend app code in inspected DB artifacts; README states "No FastAPI application is implemented here" and gives future integration contract. (`backend/db/README.md:190-192`)

## 2. How to read this context

- **VERIFIED source of truth order:** `backend/db/migrations/0001_baseline.sql`..`0005_security_final.sql` + DB tests/runner + README. `backend/db/schema.sql` is historical pg_dump reference (PG19 dump header, includes `transaction_timeout` and `\restrict/\unrestrict`) and must not be treated as final runtime shape. (`backend/db/README.md:5-17`, `backend/db/schema.sql:5-13`, `backend/db/migrations/0001_baseline.sql:1-25`)
- **VERIFIED checksum guard:** runner pins LF-canonical SHA-256 for `schema.sql` (HEAD blob) and migrations 0001-0005 (reviewed staged blobs); acceptance compares only. (`backend/db/tests/run_acceptance.py:15-25,159-163`, `backend/db/README.md:62-85`)
- **Observed workspace state (context, not DB logic):** branch `feat/backend-api`, HEAD `b16f651`; `DATABASE_CONTEXT.md` was absent before this report. (`git status/branch inspected 2026-12-21`)

## 3. Final DB architecture

### Schemas / tables (effective)

- **workspace:** `users`, `workspaces`, `workspace_members`, `projects`, `project_files`, `file_revisions`. (`0001_baseline.sql:302-389`)
- **orchestration:** `agent_runs`, `run_events`. (`0001_baseline.sql:145-183`)
- **build:** `builds`, `build_diagnostics`, `schema_migrations`. (`0001_baseline.sql:63-137`)
- **privacy:** `consent_records`, `deletion_jobs`, `privacy_audit_logs`, `privacy_requests`, `processor_registry`. (`0001_baseline.sql:190-294`)
- **app (created by 0003):** security/helper functions only (no tables). (`0003_rbac_rls.sql:50-142`)

### Core entity relationships

- **VERIFIED FKs (0001):** workspace owner/member/project/file/revision chain; project -> workspace/creator; agent_runs -> project/user; run_events -> agent_runs; builds -> project (+ run_id FK to agent_runs with ON DELETE SET NULL in 0001); diagnostics -> build; schema_migrations -> project; privacy rows -> users/requests/jobs as defined. (`0001_baseline.sql:812-988`)
- **VERIFIED integrity hardening (0002):** validates/fails on inconsistent existing data; enforces NOT NULL timestamps/is_active; adds `updated_at` triggers (`users/workspaces/projects/project_files/privacy_requests`); one-owner-per-workspace deferrable constraint triggers; `transfer_workspace_ownership()`; project creator must be workspace member; agent_run user must be project-workspace member; `builds.run_id` must belong to same project (`fk_build_run_same_project` + `uq_agent_runs_id_project`); deletion_job request/user pair integrity (`fk_deletion_job_request_user` + `uq_privacy_requests_id_user`); performance indexes. (`0002_integrity.sql:9-341`)
- **VERIFIED privacy additions (0004):** `workspace.users.erased_at`; privacy request due/fulfilled columns/checks; deletion job processor/retention/review/confirmation columns/checks; one active consent per user+purpose partial unique index; retention queue index. (`0004_privacy.sql:5-39`)

### Ownership / tenancy

- **VERIFIED:** Workspace is tenant boundary. `workspaces.owner_id` required; owner membership row required and singular (trigger-enforced). (`0001_baseline.sql:383-389,988`, `0002_integrity.sql:171-219`, `0002_integrity.sql:223-256`)
- **VERIFIED:** Projects belong to workspace and creator; creator must be workspace member. (`0001_baseline.sql:336-346,956-964`, `0002_integrity.sql:259-276`)
- **VERIFIED:** Files/revisions belong to project/file; revision creator nullable FK to users. (`0001_baseline.sql:302-328,932-980`)
- **VERIFIED:** Agent runs require project and user; run user must be member of project workspace. (`0001_baseline.sql:145-155,844-860`, `0002_integrity.sql:279-305`)
- **VERIFIED:** Builds tied to project and optional run; if run set, run must belong to same project. (`0001_baseline.sql:96-106,812-820`, `0002_integrity.sql:308-318`)
- **VERIFIED:** Privacy requests/consents/deletion jobs tied to user; deletion job must match request's user; audit logs may reference actor/request/deletion job. (`0001_baseline.sql:190-275,868-924`, `0002_integrity.sql:320-333`)

## 4. Effective final schema (table-by-table summary)

| Table | Key columns / meaning | Key constraints/indexes (effective) |
|---|---|---|
| `workspace.users` | account identity (`email` unique, `full_name`, `password_hash`, `is_active`, timestamps, `erased_at` added by 0004). | PK `id`; unique email; `password_hash` protected by 0003/0005 privilege model; `erased_at` immutable after set (0004 trigger). (`0001:354-361,542,550`, `0004:5,49-60`, `0003:165-182`, `0005:14-16`) |
| `workspace.workspaces` | tenant/workspace record, `owner_id`. | PK; FK owner RESTRICT; owner consistency deferrable trigger; owner index. (`0001:383-389,566,988`, `0002:171-219,336`) |
| `workspace.workspace_members` | membership/role (`owner/admin/member`). | PK; unique `(workspace_id,user_id)`; role CHECK; FKs cascade; owner/member-role constraints via triggers/policies. (`0001:369-375,534,558,940-948`, `0002:171-219`, `0003:235-243,368-435`) |
| `workspace.projects` | project in workspace, creator, status. | PK; status CHECK; FK workspace cascade, creator RESTRICT; creator-membership trigger. (`0001:336-346,510,956-964`, `0002:259-276`) |
| `workspace.project_files` | file path/content or storage URI. | PK; unique `(project_id,file_path)`; content/storage CHECK; FK project cascade. (`0001:319-328,502,526,932`) |
| `workspace.file_revisions` | immutable-ish revision rows (no update policy for workers; runtime/member policies control insert/read). | PK; unique `(file_id,revision_number)`; revision>0; content/storage CHECK; FK file cascade, creator SET NULL. (`0001:302-311,494,518,972-980`, `0003:272-281`) |
| `orchestration.agent_runs` | agent execution request/state. | PK; status CHECK; FK project cascade/user RESTRICT; timestamps/checks; workspace-membership trigger; `worker_login` added 0005. (`0001:145-155,430,844-852`, `0002:128-129,164-168,279-309`, `0005:41,49-52`) |
| `orchestration.run_events` | run event log. | PK bigint identity; FK run cascade; indexes. (`0001:163-183,438,860`) |
| `build.builds` | build lifecycle for project/run. | PK; status/timestamp CHECKs; FK project cascade, run same-project composite FK; `worker_login` added 0005. (`0001:96-106,406,812-820`, `0002:312-318`, `0005:42,49-52`) |
| `build.build_diagnostics` | build diagnostics. | PK bigint identity; severity/line CHECKs; FK build cascade. (`0001:63-88,398,828`) |
| `build.schema_migrations` | project schema migration record metadata. | PK bigint identity; unique `(project_id,version)`; type/execution_time CHECKs; FK project cascade. (`0001:114-137,414,422,836`) |
| `privacy.consent_records` | consent history per user/purpose. | PK; status/timestamp CHECK; FK user RESTRICT; one active grant partial unique index (`0004`). (`0001:190-201,446,892`, `0004:35-36`) |
| `privacy.privacy_requests` | DSAR/privacy request lifecycle. | PK; type/status/resolution CHECKs; due/fulfilled columns+checks (`0004`); FKs user/assignee. (`0001:262-275,470,916-924`, `0004:6-11`) |
| `privacy.deletion_jobs` | erasure/processor deletion tracking. | PK; type/status/timestamp/attempt CHECKs; request/user pair FK (`0002`); processor/retention/confirmation columns+checks (`0004`). (`0001:209-223,454,900-908`, `0002:320-333`, `0004:12-34`) |
| `privacy.privacy_audit_logs` | append-only privacy audit evidence. | PK bigint identity; FKs actor/request/job SET NULL; append-only trigger 0003; RLS restricts read/write. (`0001:231-254,462,868-884`, `0003:434-437,356-359`) |
| `privacy.processor_registry` | external processor metadata. | PK; unique processor_name; data_categories JSON array CHECK. (`0001:283-294,478,486`) |

## 5. Enum/check/domain semantics

- **VERIFIED:** statuses/types are enforced by CHECK constraints (not PG enums): member roles; project status; agent run status; build status; diagnostic severity; schema migration type; consent status; privacy request type/status; deletion job type/status. (`0001_baseline.sql:73-75,105-106,122-123,155,200-201,220-223,273-275,294,311,328,346,375`)
- **VERIFIED 0002 additions:** `valid_agent_run_timestamps` (completed>=started); owner consistency and membership invariants via triggers. (`0002_integrity.sql:164-168,171-219,259-305`)
- **VERIFIED 0004 additions:** request due/fulfilled checks; deletion retention/confirmation/completion checks; erased-account immutability trigger blocks reactivation/un-erasure. (`0004_privacy.sql:9-34,49-60`)
- **VERIFIED 0005 additions:** worker assignment requires active dispatcher context and actual worker-login membership in `site_studio_worker`; `worker_login` fixed to session user on assignment. (`0005_security_final.sql:53-83`)

## 6. Migration-by-migration evolution

- **0001_baseline (PG16 baseline):** creates schemas/tables/constraints/indexes/FKs from `schema.sql` minus PG17/dump artifacts (`transaction_timeout`, `\restrict/\unrestrict`); preserves structure. (`0001_baseline.sql:1-25`, `schema.sql:5-13`)
- **0002_integrity:** fail-closed preflight on bad existing data; NOT NULL timestamp/is_active hardening; `updated_at` triggers; owner consistency deferrable triggers + ownership transfer function; creator/member and run-user/member checks; same-project build/run linkage; deletion-job/request-user linkage; performance indexes. No silent deletes. (`0002_integrity.sql:3-8,9-99,134-341`)
- **0003_rbac_rls:** creates `app` helpers and least-privilege roles (`site_studio_runtime/worker/readonly` NOINHERIT/NOBYPASSRLS); grants; RLS enable+policies for tenant isolation; worker status-scoped policies; privacy self/admin policies; append-only privacy audit trigger; trigger/function execute hardening. Trusted GUC identity contract (`app.user_id`, `app.is_platform_admin`) documented. (`0003_rbac_rls.sql:3-26,34-52,59-142,149-182,189-457`)
- **0004_privacy:** DB privacy controls: consent history/active-grant uniqueness, subject-owned request submit/transition, scoped export/correction, erasure planning/retention/processor confirmation/atomic account purge, restricted audit. Revokes direct privacy table writes from runtime; grants function execution. Reuses existing privacy tables. (`0004_privacy.sql:1-4,35-39,76-112,140-416`)
- **0005_security_final:** creates `site_studio_auth`; removes runtime/worker/readonly `password_hash` column privileges; adds `app.auth_lookup/auth_set_password`; adds `worker_login` columns and restricts runtime worker_login writes; `assign_worker_job` binds assignment to dispatcher identity and real worker login; job-scoped restrictive worker RLS (`app.job_kind/app.job_id` + session login checks); replaces 0003 broad worker policies. (`0005_security_final.sql:1-161`)

## 7. RBAC / RLS / security model

- **Roles (VERIFIED):** `site_studio_runtime`, `site_studio_worker`, `site_studio_readonly` (0003), `site_studio_auth` (0005); all NOINHERIT/NOSUPERUSER/NOBYPASSRLS/NOCREATEDB/NOCREATEROLE. (`0003_rbac_rls.sql:34-48`, `0005_security_final.sql:4-13`)
- **Identity contract (VERIFIED):** trusted backend sets transaction-local GUCs `SET LOCAL app.user_id` and optionally `app.is_platform_admin`; missing/malformed/inactive identity fails closed. DB must not be reachable by untrusted clients; GUCs trusted only from verified backend session. (`0003_rbac_rls.sql:9-25,59-90,189-205`, `0003 tests:267-316`, `run_acceptance.py:96-119`)
- **Auth credential boundary (0005):** `password_hash` column privileges revoked from runtime/read-only/worker; only `site_studio_auth` can execute `app.auth_lookup/auth_set_password`; auth lookup returns active non-erased account hash only. (`0005_security_final.sql:14-39`, `0005 tests:62-101`)
- **Worker authorization (0005):** runtime assigns jobs via `app.assign_worker_job` (active dispatcher, project/workspace membership, live job, worker login must be member of `site_studio_worker` role); assignment stores `worker_login=session_user`. Worker RLS requires matching `app.job_kind/app.job_id` and `worker_login = session_user` and worker-role membership; run access for build only for linked run. Same-project unassigned jobs denied. (`0005_security_final.sql:41-161`, `0005 tests:103-180`, `run_acceptance.py:121-152`)
- **RLS coverage:** enabled on all domain tables (`workspace.*`, `orchestration.*`, `build.*`, `privacy.*`). (`0003_rbac_rls.sql:189-204`)
- **Privileges summary:** runtime has table DML/select (except protected users/password_hash constraints and privacy direct-write revokes in 0004) and sequence usage; readonly has broad select (users password_hash excluded); worker has narrow select/update on run/build status fields plus assigned-job read paths; auth role has only auth function usage. (`0003_rbac_rls.sql:144-182`, `0004_privacy.sql:76-82`, `0005_security_final.sql:12-52,104-105`)
- **SECURITY DEFINER hardening:** helper/trigger/privacy functions revoked from PUBLIC; execute granted minimally. (`0003_rbac_rls.sql:129-142,439-457`, `0004_privacy.sql:406-416`, `0005_security_final.sql:38-39,101-104`)
- **PROPOSED/required by README (not implemented in DB):** FastAPI must authenticate externally, set GUCs only on trusted server-side transaction, clear on commit/rollback, never expose DB roles/SQL to clients, use separate auth/admin-plane services, pool-reset discipline. (`backend/db/README.md:192-237`)

## 8. Privacy / compliance DB controls

- **VERIFIED controls (DB-level):** consent history append/update-by-function only; subject-owned request submission; assignee/admin lifecycle transitions; scoped self export/correction functions; erasure planning for account + all registered processors (including inactive); retention holds block purge/processor completion; processor deletion confirmation reference required for completion; account erasure physically purges subject-linked operational data and pseudonymizes account but preserves FK-required stub and restricted audit evidence; append-only/restricted audit. (`0004_privacy.sql:35-416`, `0004 tests` cases around lines 68-314)
- **VERIFIED fail-closed conditions:** inactive/missing/malformed identity; wrong assignee; invalid transitions; missing review reference; owned workspaces/projects/revisions/live jobs blocking erasure; missing processor confirmation; duplicate active-consent/invalid legacy rows cause migration/function/constraint failures as designed. (`0004_privacy.sql:63-75,150-225,312-404`, `README:352-375`)
- **NOT legal compliance / gaps (VERIFIED from README/tests):** no legal determination, no automatic scheduler/alerts, no processor contact/verification, no backup/cache/object-storage/log purge, no frontend/FastAPI, no complete anonymization claim. Pseudonymous residual evidence remains (UUID stub, audit/request/job records). (`backend/db/README.md:239-375`)

## 9. Indexes / constraints / triggers / functions

- **Indexes (selected):** 0001 btree indexes on project/build/run/request/job/audit/consent lookups; 0002 adds owner/member/project-status/run-date/privacy/deletion composite indexes; 0004 adds one-active-consent partial unique index and retention queue index. (`0001_baseline.sql:573-758`, `0002_integrity.sql:336-341`, `0004_privacy.sql:35-39`)
- **Constraints/triggers:** PK/FK/UNIQUE/CHECK from 0001; integrity/ownership/membership/same-project/updated_at triggers from 0002; membership escalation + privacy audit no-update triggers from 0003; erased-account immutability and privacy audit mutation triggers from 0004. (`0001:73-75,105-106,122-123,155,200-201,220-223,273-275,294,310-311,328,346,375,398-566,812-988`, `0002:134-333`, `0003:368-437`, `0004:49-61,131-138`)
- **Functions (effective surface):** app identity helpers (`current_user_id/is_platform_admin/is_active_user/is_member/member_role/workspace_of_project`), app auth (`auth_lookup/auth_set_password`), app worker/job (`assign_worker_job/worker_job_id/worker_project`), workspace integrity/admin (`tg_set_updated_at/tg_check_workspace_owner/transfer_workspace_ownership/tg_project_creator_must_be_member/tg_prevent_self_promotion`), orchestration (`tg_agent_run_user_must_be_member`), privacy ops (`record_consent/submit_request/transition_request/export_personal_data/correct_profile/plan_erasure/set_retention/advance_processor_deletion/erase_account` + trigger helpers). (`0003_rbac_rls.sql:59-142,368-437`, `0002_integrity.sql:134-305`, `0004_privacy.sql:49-75,114-416`, `0005_security_final.sql:20-104`)

## 10. Verification / test status

- **VERIFIED runtime (this session):** `python backend/db/tests/run_acceptance.py` passed on disposable PostgreSQL 16.16 container. Passed: LF-canonical checksum check; migrations 0001-0005; tests 0002-0005; 5 simultaneous authenticated TCP connections (identity isolation, rollback/commit clearing, pool reuse, worker assignment/revocation, auth connection). Container removed. (`backend/db/tests/run_acceptance.py:159-209`, command output 2026-12-21)
- **VERIFIED test coverage by suite:** 0002 integrity positive/negative + preflight behavior; 0003 RBAC/RLS non-superuser role checks, missing/malformed/inactive identity, cross-workspace denial, admin/member boundaries, worker status limits; 0004 privacy lifecycle/consent/export/correction/erasure/retention/processor/audit denial paths; 0005 auth separation, worker job assignment/forgery/scope/reassignment. (`backend/db/tests/0002_integrity_test.sql`, `0003_rbac_rls_test.sql`, `0004_privacy_test.sql`, `0005_security_final_test.sql`)
- **NOT VERIFIED:** production deployment, backup/restore, external processor integrations, FastAPI wiring, performance/load beyond provided tests, object-storage deletion.

## 11. Known gaps / risks / follow-ups

- **VERIFIED gaps from README:** FastAPI not implemented; must wire identity contract carefully; processor/backups/caches/object storage/external systems outside DB; shared/unattributed personal content needs manual reviewed remediation; export excludes inaccessible former-workspace/other-user data; large export streaming/pagination needed; privileged operator/DBA remains trust boundary; legacy free-text audit payloads not retroactively scrubbed. (`backend/db/README.md:190-237,295-375`)
- **VERIFIED security-sensitive areas:** `password_hash` handling depends on keeping auth path separate (`app.auth_lookup/set_password`) and never exposing DB roles; worker scope depends on assignment discipline and transaction-local GUCs. (`0005_security_final.sql:14-161`, `README:221-237`)
- **INFERRED operational follow-up:** before production, add service-layer authorization/tests for admin plane, pool reset/timeout discipline, migration CI with same checksum+disposable-PG runner, and documented processor/backup erasure runbooks.
- **NOT VERIFIED:** whether any environment outside this repo has already applied these migrations or contains conflicting legacy data.

## 12. Safe next step for backend development

- **PROPOSED next step (minimal):** build FastAPI DB integration layer that enforces the documented identity contract: dedicated DB roles/DSNs (`runtime/auth/readonly/worker`), transaction-local `SET LOCAL app.user_id`/`app.is_platform_admin`/worker job GUCs, no raw SQL exposure, no client-provided identity. (`backend/db/README.md:192-237`, `0003_rbac_rls.sql:9-25`, `0005_security_final.sql:53-104`)
- **PROPOSED next step:** implement repository/service methods only around exposed safe surfaces (normal tables under RLS; auth via `app.auth_lookup/auth_set_password`; worker via `app.assign_worker_job` + job GUCs; privacy via `privacy.*` functions) and add integration tests against disposable PG16 using `backend/db/tests/run_acceptance.py` pattern.
- **PROPOSED guardrails:** keep `schema.sql` immutable; treat migrations as append-only; preserve LF checksum workflow (`.gitattributes`, runner pins) when adding future migrations. (`backend/db/README.md:104-148`, `backend/db/tests/run_acceptance.py:15-25`)
