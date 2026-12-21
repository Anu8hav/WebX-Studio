# Final backend handoff

Date: 2026-12-22. Checkpoint status: **CHECKPOINT READY** for a later, explicitly authorized commit. This is not deployment or live integration acceptance.

This checkpoint only inspected Git metadata and changed files and created this document. No tests were rerun, application code changed, files staged, commits created, branches changed, remotes fetched, or databases accessed. The frozen [integration contract](FINAL_INTEGRATION_CONTRACT.md) remains separate and unchanged.

## Repository identity and preserved state

| Repository | Branch | HEAD |
|---|---|---|
| `D:/projects/Webx-Studio` | `feat/backend-api` | `e5858182950b53c346cbf54c1de9bf7cc582e377` |
| `D:/projects/Temp_Push/AI_Web` | `feat/ai-orchestration-final` | `2af227cab6c69ef1ca823beb96e9248618b1e44f` |

Configured fetch and push remotes are identical for each named remote:

- Primary `origin`: `https://github.com/Anu8hav/WebX-Studio.git`.
- AI `origin`: `https://github.com/srudeep47/AI_Web.git`.
- AI `target`: `https://github.com/Anu8hav/WebX-Studio.git`.

These are local configuration observations; remote reachability and remote branch tips were not checked. Both indexes are empty.

Primary has no stash entries. AI retains exactly one existing entry, untouched:

```text
stash@{0}
799b3dff6b9f279a2c0794e493314c3304e6f597
On feat/ai-orchestration-final: Preserve preexisting AI_Web environment template deletion
```

The stash was neither applied, popped, dropped nor modified. Local credentials, ignored state/checkpoints and virtual environments are excluded from the intended commits.

## Implemented contracts

| IDs | Implemented behavior |
|---|---|
| W1 | Bearer project listing with legacy Basic support; current project head, revision and source hash. |
| W2 | Authenticated workspace membership listing. |
| W3 | Authenticated project source manifest and revision-pinned batch retrieval, with path/size/hash checks. |
| W4 | Durable project/run idempotency and dispatch intent; exact replay does not create another run or implicitly dispatch. |
| W5 | Workspace-authoritative lifecycle with safe Agent observations and honest dependency availability. |
| W6 | Bounded event polling with sanitized messages and metadata. |
| W7 | Durable approve/revise/reject plan commands bound to the displayed plan hash. Plan decisions do not commit source. |
| W8 | Atomic cancellation and grant revocation, durable stop delivery and separate cleanup status. |
| W9 | Exact-candidate remote preview commands/status/URL; user authorization on each access; URL responses use no-store. |
| W10 | Assignment-bound stored-command verification, narrow persisted preview-source projection and stop-only recovery proof. |
| A1 | Safe, bounded internal run/event projection with project/base matching. |
| A2 | Proof-verified durable command acknowledgement/deduplication and execution, including stop recovery after credential loss. |
| A3 | Bound command execution and cleanup status for delivery reconciliation. |
| A4 | Exact-session remote preview status/URL adapter; no local preview fallback. |

AI includes client adapters for frozen B1–B3: durable Build operation keys, synchronous 200/asynchronous 202 handling, uncertain-outcome reconciliation, operation cancellation and candidate-bound preview calls. This assignment does not implement or certify the Build server.

P0 boundaries remain: current membership/RLS, original run user and candidate creator checks; Workspace-only signing private key; credentials excluded from graph/checkpoint state and public projections; no remote-to-local persistence fallback; only authenticated user `PATCH /projects/{project_id}/files` with exact candidate/base/hash and `approved:true` commits a revision. Completed-run recovery restores receipt/preview authority without generation delegation. Generated stack remains `vue-fastapi-postgres`.

## Environment and runtime requirements

Configure secrets through private environment/secret delivery. Do not copy actual values into examples, documentation, frontend variables, generated source or preview requests.

| Service | Requirements |
|---|---|
| Workspace | Separate `RUNTIME_DATABASE_DSN` and `AUTH_DATABASE_DSN` with the existing least-privilege roles; strong `SESSION_SECRET`; `SESSION_TTL_SECONDS`; explicit `CORS_ORIGINS`. |
| Workspace to AI | `AGENT_SERVICE_URL`; `INTERNAL_SERVICE_KEY`; `INTERNAL_SERVICE_IDENTITY=site-studio-agent`; matching authorized service identity. |
| Delegation | Workspace alone holds `DELEGATION_PRIVATE_KEY`; configure `DELEGATION_PUBLIC_KEY`, issuer/audience and authorized services. `DELEGATION_TTL_SECONDS` is capped at 300; configure refresh lifetime as required. |
| AI persistence | `PERSISTENCE_MODE=remote`, `WORKSPACE_SERVICE_URL`, `INTERNAL_SERVICE_TOKEN` matching Workspace's internal key. Preserve `SITE_STUDIO_STATE_DIR` and `CHECKPOINTS_DIR` across restarts. No Workspace private signing key here. |
| AI to Build | `BUILD_PROVIDER=http`, `BUILD_SERVICE_URL`, preferably distinct `BUILD_SERVICE_INTERNAL_KEY` matching the Build server. Empty Build key retains the P0 fallback to `INTERNAL_SERVICE_TOKEN`. |
| Timeouts | `BUILD_SERVICE_READ_TIMEOUT_SECONDS=1080` remains the temporary Build client setting; Workspace calls retain their existing separate timeout configuration. Do not infer an enforced Build server deadline from the client timeout. |
| Production isolation | Keep AI/Build and debug endpoints internal. AI production requires `API_KEY`; set `ENABLE_LOCAL_PREVIEW_RUNNER=false`. Keep generated preview origins outside the platform credential boundary. |
| Models/tracing | Supply model provider configuration only for separately authorized execution. Keep `LANGSMITH_TRACING=false` for offline verification; never place service capabilities in prompts or traces. |

Workspace needs migrations through `0011_final_integration.sql` before using the new command/idempotency ledger. Migration application to a persistent environment is not authorized or performed by this handoff. Coordinate migration history and deployment with the runtime owner.

## Migration integrity

Migrations 0001–0010 are unchanged in both index and working tree relative to the primary HEAD above. Read-only `git rev-parse HEAD:<path>`, index blob lookup and `git hash-object --path=<path>` comparisons all matched. Working-tree comparisons use Git's configured normalization, including line endings.

| File under `backend/db/migrations/` | Matching HEAD/index/working-tree Git blob |
|---|---|
| `0001_baseline.sql` | `d5b055e4ddbea192a15b4b8a91ae10a52a11a3c9` |
| `0002_integrity.sql` | `ee04b647a3b087e076a741e2fb74bbed5c669e7d` |
| `0003_rbac_rls.sql` | `cffddd84261405d7f8b39f0338339b88bba1ae88` |
| `0004_privacy.sql` | `52e774775e487d9567d16d7b60d25c6d9a177296` |
| `0005_security_final.sql` | `2af8d686ff6432d79167220fa25127d86def5338` |
| `0006_backend_integration.sql` | `10ad6c672e07d11b909f34b41f22b22dc52f4bb4` |
| `0007_backend_integrity.sql` | `98de0bd3dae1564e26dc6e57827eac2ed5bb2c28` |
| `0008_application_databases.sql` | `847e47d897f1a82bd5873b8ae009daa7d961277c` |
| `0009_auth_and_agent_persistence.sql` | `bc25e993bdc3d3a5c36fefcd958856301e26b496` |
| `0010_agent_run_delegation.sql` | `d9b4458e08430f24e7da31ae87b68b307dbd9aa0` |

Only migration `0011_final_integration.sql` is new. No earlier migration is included in the commit inventory.

## Existing verification evidence

No tests were run during this checkpoint. Results below come from the completed implementation and the preceding independent verification turn.

| Suite | Implementation report | Independently observed latest run |
|---|---|---|
| Workspace, all disposable DB opt-ins enabled | 142 passed | **142 passed**, no skips, 7 warnings, 71.05 seconds |
| AI, mocked dependencies | 48 passed | **48 passed**, 4.76 seconds |

Workspace used disposable PostgreSQL 16 with real runtime roles/RLS, not the persistent development database. Existing warnings concern Starlette TestClient deprecation and short test-only JWT keys. AI used mocked providers/services, disabled inherited Gemini credentials and blocked external HTTPX transports. The preceding verification also set `LANGSMITH_TRACING=false`.

The preceding sandboxed TestClient runs stalled and were interrupted; approved runs outside the sandbox produced the results above. Both repositories passed `git diff --check` in that verification turn. No new test or lint execution is claimed here.

Coverage includes authenticated source reopening, tenant denial, idempotency/replay races, safe progress projection, stale plan rejection, exact user-only commit, cancellation/commit serialization, resulting-state correctness, grant rotation/revocation, membership-loss cleanup, proof-loss stop recovery, receipt recovery, Build operation reconciliation and preview-origin credential isolation.

## Changed-file review and exact intended commit inventories

Review covered tracked diffs and new files, including tests, migration privileges, environment examples and credential handling. No exposed live credential or unrelated implementation modification was identified. Credential-pattern matches in AI files were environment-variable names or explicit fake test values, not live credentials. Real local `.env` files and ignored runtime data were not opened or included. This is a scoped changed-file review, not a full history or deployment security audit.

There are no frontend, Build server, dependency-manifest or deployment changes in either inventory. Minor test-fixture updates supply required idempotency keys and reflect the frozen lifecycle/cancellation contract. No dependency upgrades or generated-stack expansion are included.

The following are proposed file sets only. Nothing is staged, and commit creation still requires authorization. Paths are relative to the named repository. `M` means modified tracked file; `N` means new/untracked file.

### Intended primary backend commit: 13 files

```text
M backend/workspace-service/app/b03_service.py
M backend/workspace-service/app/b06_service.py
M backend/workspace-service/app/contracts.py
M backend/workspace-service/app/delegation_service.py
M backend/workspace-service/app/i03_service.py
M backend/workspace-service/app/main.py
M backend/workspace-service/tests/test_b05_b06_i03_db.py
M backend/workspace-service/tests/test_p0_delegation.py
N backend/db/migrations/0011_final_integration.sql
N backend/db/tests/final_integration/privileges.sql
N backend/workspace-service/app/integration_service.py
N backend/workspace-service/tests/test_final_integration.py
N docs/FINAL_BACKEND_HANDOFF.md
```

### Intended AI backend commit: 11 files

```text
M .env.example
M app/adapters/build_provider.py
M app/adapters/models.py
M app/adapters/persistence.py
M app/graph.py
M app/main.py
M app/settings.py
M app/store.py
N app/integration_commands.py
N tests/conftest.py
N tests/test_final_integration.py
```

### Separate primary contract documentation commit: 1 file

```text
N docs/FINAL_INTEGRATION_CONTRACT.md
```

This existing coordinator-owned contract file is excluded from both backend commit sets. It was not edited during this checkpoint. Primary's complete changed-file inventory is the 13 backend/handoff files plus this separate contract file; AI's complete inventory is the 11 files above.

## Accidental Gemini request

During the initial implementation test run, one new AI test inherited the checkout's configured Gemini credential despite receiving a fake model. It entered the live coding path before timing out. Provider receipt, successful execution and billing remain **unconfirmed**; neither a free request nor absence of a charge is asserted. Exact provider-side accounting has not been checked.

The implementation then disabled inherited Gemini configuration for tests and added the autouse offline fixture in `tests/conftest.py`, which blocks external HTTPX transport and isolates test state/checkpoints. Integration settings explicitly use an empty Gemini key and disable tracing. Subsequent successful mocked test runs do not establish what happened to the earlier request. No provider credential or request payload is recorded in this handoff. No further live request or billing lookup was made for this checkpoint.

## Known limitations and next gate

- B1–B3 client behavior was verified against mocks. Compatibility with the completed parallel Build server and full disposable Compose acceptance remain unverified.
- Actual Daytona build execution, server-enforced global deadlines, sandbox termination, autonomous preview expiry and restart cleanup have not been established by these backend tests.
- No successful live model-to-build-to-preview flow, Azure deployment, cloud provisioning or persistent migration application is claimed.
- Preview runtime uses disposable SQLite; it is not evidence of generated PostgreSQL persistence, migration or health success.
- Existing workspace membership permits source writes; this work does not add viewer/editor or per-project ACL separation.
- Existing signed preview links can remain usable until provider expiry after access is revoked. New URL issuance still requires current authorization.
- Separate Build credentials are configurable; production must actually supply them to avoid the compatibility fallback.
- Durable AI command/build records and graph checkpoints require retained storage. Lost assignment credentials require verified Workspace recovery; cancelled runs must use stop-only recovery, never generation redispatch.

No checkpoint blocker was identified. Next integration gate is coordinator-run disposable Compose acceptance against the completed Build implementation. Any paid live proof, persistent database migration, commit, push, merge or provisioning requires separate authorization.
