# Site Studio development handoff

Updated 2026-12-21 after generated-application database extension. Branch: `feat/backend-api`. B04 starting baseline: `91ee224db9402ba24e3d3b1619ac83e367870441`. B03.1 baseline: `fdaec1ba6a8cc456a25e9f7c7b3166f4c0f3ddd6`. Approved for two focused feature-branch commits and push. No merge, branch change or persistent development DB migration.

## Status

- **B01 complete.** FastAPI foundation in `backend/workspace-service/`.
- **B02 complete and technically accepted.** Source persistence/restoration/ZIP export proof.
- **B03 complete.** Additive DB extension and service-level integration from baseline `fdaec1b`.
- **B03.1 checkpoint accepted.** Security hardening implemented; remaining limitations documented below.
- **B04 complete.** Reusable DB boundary, separate auth/runtime sessions, safe config/connection failures and DB readiness added. B05/B06 remain out of scope. Stop before B05.
- **Generated-application database extension complete (database only).** Additive `0008` metadata, provisioner identity, RLS and build sandbox reference; no service or sandbox implementation.
- `schema.sql` and migrations `0001`–`0007` are unchanged. B03.1 added `0007_backend_integrity.sql`; B04 added no SQL artifacts; this extension adds only `0008_application_databases.sql`.

## B04 changes

New files:
- `backend/workspace-service/app/database.py`

Modified:
- `backend/workspace-service/app/main.py`
- `backend/workspace-service/app/b03_service.py`
- `backend/workspace-service/tests/test_health.py`
- `backend/workspace-service/tests/test_projects.py`
- `backend/workspace-service/tests/test_projects_db.py`
- `backend/workspace-service/README.md`
- `docs/DEVELOPMENT_HANDOFF.md`

B04 adds:
- DSN validation for presence, parseability and distinct auth/runtime roles; failures return safe messages with no credentials.
- Short-lived connections with a five-second connect timeout; auth and runtime never share a DSN in the normal request path.
- `runtime_session(user_id, dsn=None, *, is_platform_admin=False)` sets `app.user_id` and `app.is_platform_admin` transaction-locally; exceptions roll back and close the connection.
- `/ready` checks DB config and connectivity while `/health` stays liveness-only.
- `AgentAdapter` documentation that the boundary is payload-only: no auth, DB, network, retry or sandbox lifecycle calls, and no real provider/Daytona adapter.

## Generated-application database extension (database only)

New files:
- `backend/db/migrations/0008_application_databases.sql`
- `backend/db/tests/0008_application_databases_test.sql`

Modified:
- `backend/db/README.md`
- `backend/db/tests/run_acceptance.py`
- `docs/DEVELOPMENT_HANDOFF.md`

Migration `0008` adds:
- `workspace.application_databases` with `project_id` primary key, `RESTRICT` FK to `workspace.projects`, unique database/role names, nullable opaque `secret_ref`, the six required statuses and server-enforced identity/lifecycle transitions.
- A project-delete guard: non-cleaned associations block deletion; a confirmed `deleted` row is removed so deletion can proceed.
- RLS using existing active-user/workspace-membership helpers. Runtime and readonly can read non-secret columns only; the new `site_studio_app_provisioner` alone has DML and `secret_ref` access. No admin bypass, elevated role attributes or changes to auth/worker/runtime privileges.
- Nullable `build.builds.sandbox_id` with an opaque-format CHECK, linked to the existing build row.
- SQL regressions for constraints, grants, RLS, lifecycle, deletion protection, cross-project isolation and sandbox linkage. Acceptance pins `0008` and proves a `0007`→`0008` upgrade with existing project data.

## B03.1 changes

New files:
- `backend/db/migrations/0007_backend_integrity.sql`
- `backend/db/tests/0007_backend_integrity_test.sql`

Modified:
- `backend/workspace-service/app/b03_service.py`
- `backend/workspace-service/tests/test_b03_service_unit.py`
- `backend/workspace-service/tests/test_b03_database.py`
- `backend/db/tests/0006_backend_integration_test.sql` (existing fixture manifest now includes `sha256`; migration unchanged)
- `backend/db/tests/run_acceptance.py` (pinned `0006` and `0007`; checksum output says `0001`–`0007`)
- `docs/DEVELOPMENT_HANDOFF.md`

Migration `0007` adds:
- Primary keys on `orchestration.project_messages`, `orchestration.project_plans` and `workspace.project_snapshots`. The `0006` unique `(project_id, revision)` constraint remains.
- `app.valid_snapshot_manifest(jsonb)` and a CHECK constraint requiring manifest entries with non-empty paths, positive integer revisions, lowercase SHA-256 strings and no duplicate/conflicting paths.
- Revocation of runtime `UPDATE`/`DELETE` on all three B03 tables, leaving append-only `SELECT`/`INSERT`.
- `build.protect_source_snapshot()` AFTER UPDATE trigger: once set, `source_snapshot_id` cannot be rewritten or cleared; FK cleanup after snapshot deletion/erasure is still allowed.
- Replacement of `privacy.erase_account(uuid,text)` to delete B03 conversation, approved plans and snapshots for the erased subject.
- Least-privilege `EXECUTE` grants only to `site_studio_runtime` for the two new functions.

## Findings

| # | Finding | Status | Minimal correction and evidence |
|---|---|---|---|
| 1 | Primary keys and uniqueness | **FIXED** | `0007` adds three PK constraints; `0007_backend_integration_test.sql` asserts them. `0006` `(project_id, revision)` uniqueness retained and exercised by concurrency test. |
| 2 | Snapshot manifest and SHA-256 integrity | **FIXED** | DB CHECK validates manifest shape/hash format/paths. Service `_validate_manifest` validates on create and restore; restore recomputes SHA-256 and rejects mismatches. Tests reject missing hash, bad hash, conflicts and tampered content. |
| 3 | Cross-platform path validation | **FIXED** | `_safe_path` rejects backslashes, colons (drive prefixes), UNC `//`, traversal, absolute paths, empty segments and blocked files/dirs. `_validate_paths` rejects case-insensitive duplicates and ancestor/file conflicts. Unit and DB tests cover `C:/`, `C:relative`, `//server/share`, `../`, `a.txt` + `a.txt/b.py`. |
| 4 | Privacy erasure coverage | **FIXED** | `0007` extends `privacy.erase_account` to delete `project_messages`, `project_plans` and `project_snapshots`; linked build provenance clears through FK. SQL test asserts rows gone, provenance null and subject erased. |
| 5 | Concurrent plan revision allocation | **FIXED** | `approve_plan` takes a transaction-scoped advisory lock keyed by project before `MAX(revision)+1`; transaction and unique constraint retained. 12 concurrent calls allocated 12 contiguous revisions. |
| 6 | Least-privilege grants and RLS | **FIXED** | Runtime now has `SELECT`/`INSERT` only on B03 tables; readonly `SELECT`; worker no access; no PUBLIC grant on new functions. RLS still fixes actor columns to `app.current_user_id()`. Tests verify grants and deny cross-user actor impersonation. |
| 7 | Build provenance immutability | **FIXED** | `link_build` only links an unlinked build; DB trigger blocks any later rewrite/clear while the snapshot exists. Tests reject service and direct SQL rewrites; erasure-driven FK clearing still passes. |
| 8 | Server-controlled message roles | **FIXED** | Public `append_message(user, project, content, dsn)` has no role parameter and always writes `role='user'`. Trusted backend flow uses private `_record_message`; clients cannot choose assistant/system or impersonate another actor. Signature and RLS tests verify this. |

Checkpoint review identified residual limitations documented below.

## Verification

From `backend/workspace-service`:

```bash
.venv/bin/python -m pytest -q
# 42 passed, 8 skipped, 1 warning (Starlette/httpx deprecation)

RUN_DB_INTEGRATION=1 RUN_B02_PROOF=1 .venv/bin/python -m pytest -q tests/test_b02_source_restore.py
# 1 passed: B02 source restoration and ZIP proof on disposable PG16

RUN_B03_PROOF=1 .venv/bin/python -m pytest -q tests/test_b03_database.py
# 4 passed: B03 reopen/continue plus B03.1 integrity, concurrency and authorization

RUN_DB_INTEGRATION=1 RUN_B02_PROOF=1 RUN_B03_PROOF=1 .venv/bin/python -m pytest -q
# 50 passed, 1 warning
```

B04 verification from `backend/workspace-service`:

```bash
.venv/bin/python -m pytest -q
# 46 passed, 11 skipped, 1 warning (Starlette/httpx deprecation)

RUN_DB_INTEGRATION=1 .venv/bin/python -m pytest -q tests/test_projects_db.py
# 6 passed, 1 warning

RUN_DB_INTEGRATION=1 RUN_B02_PROOF=1 RUN_B03_PROOF=1 .venv/bin/python -m pytest -q
# 57 passed, 1 warning
```

From repository root:

```bash
python3 backend/db/tests/run_acceptance.py
# PASS: schema and migrations 0001-0008 LF-canonical checksums
# PASS: migrations 0001-0008
# PASS: SQL suites 0002-0008
# PASS: 0007 to 0008 upgrade with existing project data
# PASS: five simultaneous authenticated TCP checks on PG16.16
# ALL DATABASE ACCEPTANCE TESTS PASSED
```

Also `git diff --check` passed.

## Integration contracts

- `get_database_settings()` — validates both DSNs and rejects missing, invalid or shared auth/runtime roles.
- `auth_session(dsn=None)` — short-lived auth-role connection for the existing `app.auth_lookup` boundary only.
- `runtime_session(user_id, dsn=None, *, is_platform_admin=False)` — runtime-role transaction with server-set, transaction-local identity and admin flag.
- `check_database()` — configuration and connectivity check used only by `/ready`.
- `append_message(user_id, project_id, content, dsn=None)` — client messages only, role fixed server-side.
- `_record_message(..., role, ...)` — private trusted backend path for assistant/system messages.
- `approve_plan` — serialized per project; revisions remain contiguous and unique.
- `create_snapshot` / `restore_project` — manifest is validated on write and SHA-256 verified on read.
- `save_sources` — rejects unsafe or conflicting relative text paths before any database write.
- `link_build` — one-shot source provenance link; database trigger is the final guard.
- `AgentAdapter.restore(payload)` — unchanged deterministic fixture boundary; no real agent or Daytona integration.

## Remaining limitations

- No real Daytona sandbox restoration call; deterministic adapter only.
- No Srudeep deliverable or agent/model dependency.
- No branching, rollback, per-file build revisions or object storage; `0008` is metadata only, with no provisioning service, secret-store integration or sandbox lifecycle registry.
- Conversation and plans remain append-only: no moderation, redaction or search API.
- Build mapping is snapshot-level, not per-file.
- Runtime remains a trusted backend role; TLS, isolated credentials and the per-process auth limiter are still required.
- Advisory locks deliberately serialize approvals per project; high-volume approvals would need a different allocator.
- B04 uses one short-lived connection per unit of work, not a pool; high request volume would need measured pool sizing.
- `/ready` checks DSN validity and TCP connectivity, not schema, grants or RLS behavior; SQL acceptance suites cover those separately.
- `is_platform_admin` is accepted only as a server-side keyword argument; no HTTP request can set it, but future trusted callers must derive it from verified server state.
- `0008` requires a future trusted provisioning session with verified `app.user_id`, secret-store writes and project-deletion cleanup order in B05+; database constraints alone do not create databases/roles or manage Daytona sandboxes.
- B05/B06 remain unstarted: no new auth endpoints, project CRUD expansion, agent/build services, Redis, Docker packaging or frontend wiring was added.

B03.1 was approved for feature-branch commit and push only. B04 and the database-only `0008` extension are complete on the same branch. Stop before B05. No merge or persistent database migration.


## B03.1 checkpoint review qualifications

- Manifest validation checks structure, not database-level
  referential integrity against every file revision.
- Restore rejects missing revisions and SHA-256 mismatches.
- Migration 0007 upgrade compatibility with existing 0006
  snapshot data remains unverified.
- Advisory locking serializes service-level plan approvals;
  direct SQL callers must follow the same convention.
- Message role enforcement depends on the trusted backend.
- Erasure coverage is not GDPR or DPDP certification.
- Reported acceptance tests were reviewed but not independently rerun.
- Development checkpoint only; not production readiness.


## B04 and 0008 checkpoint review qualifications

- B04 validates configured DSNs and distinct usernames,
  not actual connected-role privileges.
- Query-time database failures are not consistently
  translated into HTTP 503 responses.
- Provisioner DELETE privileges can bypass the intended
  application database cleanup lifecycle.
- Initial association insertion permits non-pending states.
- Secret reference format validation cannot guarantee
  that an opaque value contains no credential.
- Migration 0008 stores metadata only; actual provisioning,
  external cleanup verification and secret-store integration
  remain pending.
- Reported tests were reviewed but not independently rerun.
- Development checkpoint only; not production readiness.
