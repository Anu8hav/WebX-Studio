# Site Studio development handoff

Updated 2026-12-21. Branch: `feat/backend-api`. Expected baseline: `fdaec1ba6a8cc456a25e9f7c7b3166f4c0f3ddd6`. B03.1 development checkpoint follows that baseline. No push, merge, branch change or persistent development DB migration.

## Status

- **B01 complete.** FastAPI foundation in `backend/workspace-service/`.
- **B02 complete and technically accepted.** Source persistence/restoration/ZIP export proof.
- **B03 complete.** Additive DB extension and service-level integration from baseline `fdaec1b`.
- **B03.1 checkpoint accepted.** Security hardening implemented; remaining limitations documented below.
- **B04/B05/B06 partial.** DB-backed `GET /projects`, Basic auth and transaction-local identity remain preserved. Stop before B04.
- `schema.sql` and migrations `0001`–`0006` are unchanged. B03.1 adds only `0007_backend_integrity.sql`.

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

From repository root:

```bash
python3 backend/db/tests/run_acceptance.py
# PASS: schema and migrations 0001-0007 LF-canonical checksums
# PASS: migrations 0001-0007
# PASS: SQL suites 0002-0007
# PASS: five simultaneous authenticated TCP checks on PG16.16
```

Also `git diff --check` passed.

## Integration contracts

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
- No branching, rollback, per-file build revisions, object storage, generated-app DB provisioning or sandbox lifecycle registry.
- Conversation and plans remain append-only: no moderation, redaction or search API.
- Build mapping is snapshot-level, not per-file.
- Runtime remains a trusted backend role; TLS, isolated credentials and the per-process auth limiter are still required.
- Advisory locks deliberately serialize approvals per project; high-volume approvals would need a different allocator.

B03.1 approved for feature-branch commit and push only. Stop before B04. No merge or persistent database migration.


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
