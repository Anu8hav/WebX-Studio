# Site Studio development handoff

Updated 2026-12-21. Branch: `feat/backend-api`; base: `origin/develop` at `b16f651`.

## Accepted status

- **B01 complete.** FastAPI foundation in `backend/workspace-service/`: health, docs, config, CORS, safe errors, logging.
- **B02 complete and technically accepted.** Test-only source persistence, restoration and ZIP export proof in `backend/workspace-service/tests/`. No production ZIP endpoint, frontend change, agent integration or Daytona integration.
- **B04/B05/B06 partially implemented.** Earlier database-backed `GET /projects`, Basic auth through `site_studio_auth`/`app.auth_lookup`, bcrypt verification outside SQL, and runtime transaction-local identity are preserved but not complete milestones.
- **Database unchanged.** Approved migrations `0001`–`0005` are committed and must not be modified. `backend/db/README.md` remains the authoritative role and identity contract.
- **Frontend unchanged.** Existing Next.js prototype runs independently; no API wiring was added.
- No implementation deliverables have been received from Srudeep. Work independently with in-repository fixtures; do not search Downloads or directories outside this repository.

## Actual changed files

Modified:
- `backend/db/tests/run_acceptance.py`
- `backend/workspace-service/.env.example`
- `backend/workspace-service/README.md`
- `backend/workspace-service/app/config.py`
- `backend/workspace-service/app/main.py`
- `backend/workspace-service/requirements.txt`
- `docs/DEVELOPMENT_HANDOFF.md`

New:
- `backend/workspace-service/tests/requirements-b02.txt`
- `backend/workspace-service/tests/source_fixture_b02.py`
- `backend/workspace-service/tests/test_b02_source_restore.py`
- `backend/workspace-service/tests/test_projects.py`
- `backend/workspace-service/tests/test_projects_db.py`
- `backend/workspace-service/tests/test_source_fixture_filters.py`

No migration files were changed.

## Test commands and evidence

From `backend/workspace-service`:

```bash
.venv/bin/python -m pytest -q
# 24 passed, 4 skipped

RUN_DB_INTEGRATION=1 RUN_B02_PROOF=1 .venv/bin/python -m pytest -q
# 28 integration tests passed
```

From repository root:

```bash
python3 backend/db/tests/run_acceptance.py
# all migrations/SQL suites plus 5 concurrent TCP checks passed on PG16.16
```

B02 proof details:
- 18/18 source-file SHA-256 values matched across original, DB, restoration and ZIP extraction.
- Sample: `README.md = b1f2ce31d9919f069306ab6df86b3c25501e497e7cb2609641449f8324b8678e`.
- Restored Vue app: `npm install` and `vite build` passed.
- Restored FastAPI app: CRUD created and read 6 PostgreSQL tasks.
- Verified revisions, atomic rollback, cross-workspace read/write denial, container restart persistence, manifest inclusion, and exclusion of secrets/dependencies/caches/unsafe paths.

## Schema gaps identified for B03

- Project-wide snapshots: PARTIAL via `workspace.projects` + `workspace.project_files`/`workspace.file_revisions`; no snapshot entity or project-wide revision id.
- Conversation history and approved plans: ABSENT.
- Application database metadata: ABSENT.
- Sandbox restoration metadata: ABSENT.
- Build-to-source revision mapping: ABSENT.
- Binary source assets: `content`/`storage_uri` are text; no `bytea`, so binaries need external object storage.

Do not invent columns or modify approved migrations without review.

## Next milestone

B03: database gap analysis and necessary schema extensions. Do not implement B03 in this session. Commit and push this checkpoint to feat/backend-api only. Do not merge into develop or begin B03 without approval.
