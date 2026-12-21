# Site Studio development handoff

Updated 2026-12-21. Branch: `feat/backend-api`; checkpoint `3db5319b68f45f46447f452d5266848860c82a53`. B03 development checkpoint follows that commit.

## Status

- **B01 complete.** FastAPI foundation in `backend/workspace-service/`.
- **B02 complete and technically accepted.** Source persistence/restoration/ZIP export proof. Its pre-B03 schema-gap text was updated after B03 added support.
- **B03 complete and functional.** Small additive database extension plus service-level integration. No frontend, agent provider or Daytona implementation.
- **B04/B05/B06 partial.** Earlier DB-backed `GET /projects`, Basic auth and transaction-local identity remain preserved.
- Approved `schema.sql` and migrations `0001`–`0005` are unchanged; acceptance checksums pass. Only `0006_backend_integration.sql` was added.

## B03 implementation

New files:
- `backend/db/migrations/0006_backend_integration.sql`
- `backend/db/tests/0006_backend_integration_test.sql`
- `backend/workspace-service/app/b03_service.py`
- `backend/workspace-service/tests/test_b03_service_unit.py`
- `backend/workspace-service/tests/test_b03_database.py`

Updated B02 regression files:
- `backend/workspace-service/tests/source_fixture_b02.py` (schema support now reflects B03)
- `backend/workspace-service/tests/test_b02_source_restore.py` (B03 table names no longer treated as absent)

`0006` adds:
- `orchestration.project_messages` and `orchestration.project_plans` for append-only conversation and approved plans.
- `workspace.project_snapshots` with a lightweight JSON manifest pinned to `workspace.file_revisions`.
- `build.builds.source_snapshot_id` with a same-project composite FK for build-to-source mapping.
- Missing runtime `INSERT`/`UPDATE` RLS policies on `build.builds` and the column grants for the new provenance column.
- RLS on every new table: active workspace members only; actor columns fixed to the authenticated identity.

`app/b03_service.py` provides `save_sources`, `append_message`, `approve_plan`, `create_snapshot`, `link_build`, `load_project_state` and `restore_project`.

## Integration contracts

- **Identity:** every call opens a runtime connection and sets `app.user_id` plus `app.is_platform_admin='false'` with bound, transaction-local values.
- **Source:** `save_sources(user, project, files, revision)` writes relative text paths and one immutable `file_revisions` row per file.
- **Reopen:** `load_project_state(user, project)` returns project metadata, ordered conversation, latest approved plan and latest snapshot. RLS hides projects outside the member's workspace.
- **Continue:** `append_message` and `approve_plan` append only; no update/delete policy exists.
- **Snapshot:** `create_snapshot` captures the latest content revision per path with SHA-256 in its manifest. `restore_project` resolves the pinned revisions back to exact text content.
- **Build link:** `link_build` sets `build.builds.source_snapshot_id` idempotently; the FK prevents cross-project snapshots.
- **Agent boundary:** `AgentAdapter.restore(payload) -> dict`. `DeterministicAgentAdapter` validates payload shape only. Srudeep can implement this later without changing the DB or service. No dependency on his frontend, model provider or internal agent structure.

Payload: `{project_id, snapshot_id, source_revision, files, conversation, approved_plan}`.

## Verification

```bash
cd backend/workspace-service
.venv/bin/python -m pytest -q
# 35 passed, 5 skipped

RUN_B03_PROOF=1 .venv/bin/python -m pytest -q -s tests/test_b03_database.py
# 1 passed: real PG16, restricted runtime role, filtered permissions,
# reopen/continue, snapshot pinning, build mapping, RLS denial

RUN_DB_INTEGRATION=1 RUN_B02_PROOF=1 RUN_B03_PROOF=1 .venv/bin/python -m pytest -q
# 40 passed
```

From repository root:

```bash
python3 backend/db/tests/run_acceptance.py
# 0001-0005 checksums, all migrations including 0006, all SQL suites including
# 0006, and five simultaneous TCP permission checks passed on PG16.16
```

B03 evidence: 4 files restored from the pinned snapshot; Unicode, multiline and empty file preserved; conversation and plan survived reopening; source revisions tracked `1 -> 2`; cross-workspace read/write denied; runtime role verified for all new writes and `build.builds.source_snapshot_id` update.

## Remaining limitations

- No real Daytona sandbox lifecycle or restoration call; deterministic adapter only.
- No Srudeep agent/model implementation yet.
- No advanced branching, rollback, per-file build revision table, object storage for binaries, persistent generated-app database provisioning or sandbox registry.
- Conversation and plans are append-only; no moderation, redaction or search API.
- Build mapping is snapshot-level, not per-file.
- Runtime remains a trusted backend role; TLS, isolated credentials and the per-process auth limiter are still required.

Next integration requirement: implement `AgentAdapter.restore` against the chosen Daytona/agent runtime. B03 checkpoint approved for feature-branch commit and push only. No merge without review.

## B03 checkpoint review findings

Resolve before live agent integration or merge:
- Missing primary keys on the three new tables.
- Snapshot hash verification and manifest integrity.
- Windows drive-qualified source path rejection.
- Privacy erasure coverage for new tables.
- Concurrent plan revision allocation.
- Least-privilege grants for append-only tables.
- Build provenance immutability.
- Server-controlled message roles.

Passing acceptance tests do not establish production readiness.
