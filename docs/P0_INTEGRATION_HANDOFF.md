# WebX Studio P0 integration handoff

Implementation starts from Webx-Studio `fa938146a470a8635d0b88e7cea3e409733ef3c4`
and AI_Web `9bfc6559aba676d1a1940f55a3f4be61dc662f41`. The Build Service reference
at `4a3042578674b5f62d810f5f8b7f1ffdc748b239` remains read-only. No customer
frontend changes, commits, branch changes, or persistent database operations.

## Authentication and assignment

Workspace verifies its existing Bearer user session, including session revocation
and active-account checks. `POST /projects/{project_id}/runs` accepts only a prompt;
it derives the user, workspace, current base snapshot, run UUID and assigned
service on the server. Unknown identity/administrator/assignment fields fail
validation. Project selection still requires current membership through runtime RLS.

The response contains public run metadata and `dispatched`, never credentials.
Workspace sends the random run assignment capability directly to Agent Service
`POST /internal/runs`, authenticated with `X-Internal-Service-Key`. Only a SHA-256
capability hash persists. The reusable assignment capability expires after 24 hours;
verified user redispatch rotates and revokes all old grants. It is assignment proof,
not a delegation JWT. A service key and known run UUID cannot acquire delegation.

`INTERNAL_SERVICE_KEY` maps to exactly one configured principal,
`INTERNAL_SERVICE_IDENTITY=site-studio-agent`; a body cannot select a service.
This P0 configuration does not provide a registry of independently keyed agents.

## Delegation contract

Service-only endpoints use `X-Internal-Service-Key`:

| Endpoint | Body / purpose |
|---|---|
| `POST /internal/delegations/issue` | `run_id`, `scope`, `run_authorization_grant` |
| `POST /internal/delegations/renew` | `run_id`, `scope`, `refresh_token` |
| `POST /internal/runs/{run_id}/state` | Assignment grant; optional state transition and exact candidate binding |

Issue/renew returns `token`, `refresh_token`, `expires_at`, `scope`, `run_id`,
`project_id`, `workspace_id`, `base_revision`. RS256 JWTs have a 300-second default
lifetime, capped at 300 seconds. Claims: `iss`, `aud`, `sub`, `user`, `service`,
`workspace`, `project`, `run`, `base_revision`, space-separated `scope`, `iat`,
`exp`, `jti`. Scopes are limited to `project.files.read` and
`project.candidates.write`; no revision-commit scope exists.

Workspace alone receives `DELEGATION_PRIVATE_KEY`. Verification pins RS256 and
checks issuer, audience, timing, scopes, service, persisted JTI, all resource
bindings, current membership and active run status. Source/candidate operations
also recheck grants in their database transaction and lock the run/grant against
concurrent cancellation/revocation. Missing credentials and failed delegation
never fall back to user or local authorization. Mixed user/service credentials fail.

Refresh is independently authenticated with the service key plus an opaque
refresh capability. Refreshes rotate once under database row locks, recheck
assignment and current access, and cannot broaden scope. An expired JWT cannot
authorize refresh. Cancelled, completed, failed and revoked runs cannot renew.
Starting a generation phase independently revalidates assignment and acquires
fresh delegation, so credentials are not carried across long human approval waits.
Expired assignment proof returns a redispatch requirement before plan resumption.
Ordinary delegated source access is limited to pending/running runs; approval
receipts are retrieved separately using service identity and assignment proof.

Agent credentials live only in `RemoteWorkspaceClient` memory, separate from graph
state, RunStore, prompts, traces and checkpoints. Remote source failures and
candidate persistence failures stop the run; they never select local persistence.
SQLite/JSON checkpoints remain orchestration recovery artifacts, not the source
of truth. Do not enable raw HTTP header/body capture in infrastructure logs.

## Approval and recovery

1. Workspace authorizes a run and dispatches it to Agent Service.
2. The graph retrieves delegated manifest/files pinned to the authorized base.
3. Generation persists each candidate remotely before build verification.
4. Successful build and quality review set `awaiting_user_approval`, bound to the
   exact persisted candidate ID and source hash. Failed repairs do not reach approval.
5. The verified user inspects `GET /projects/{project_id}/runs/{run_id}` and
   `GET /projects/{project_id}/candidates/{candidate_id}`.
6. The user explicitly approves through `PATCH /projects/{project_id}/files`:

```json
{
  "project_id": "<project UUID>",
  "candidate_id": "<reviewed candidate UUID>",
  "run_id": "<authorized run UUID>",
  "expected_revision": "<authorized base snapshot UUID>",
  "source_hash": "<exact reviewed source hash>",
  "approved": true
}
```

This route accepts a user session only. It verifies current project membership,
candidate creator, run, ready candidate, source hash and current head before an
atomic immutable revision commit. `approved_by` is ignored as identity evidence.
Exact approval replays return the original revision; altered or stale approvals
conflict. The run becomes completed. Service/delegation credentials cannot commit.

Workspace then notifies Agent Service
`POST /internal/runs/{run_id}/approval`. Agent verifies the exact persisted user
commit receipt with its independently held assignment proof before resuming its
graph interrupt. It never promotes source itself. Notification failure does not
roll back a durable user commit. Internal `/v1/runs/{run_id}/review` also verifies
the receipt before accepting an approval decision in remote mode.

`POST /projects/{project_id}/runs/{run_id}/resume` verifies the original user and
current access, rotates assignment grants and redispatches the same run. It can
recover an awaiting approval checkpoint after process restart, including a missed
notification after commit. Redispatch of completed runs restores receipts only;
it does not allow issuance, renewal or generation. Cancelled runs cannot resume.
`POST /projects/{project_id}/runs/{run_id}/cancel` revokes grants immediately.

Keep SQLite graph/RunStore storage across restarts. Lost credentials require a
verified Workspace redispatch; remote runs are not automatically recovered using
unauthenticated local state. If the orchestration checkpoint itself is lost after
commit, redispatch can recover the approved receipt without claiming a local export.
Local standalone mode remains available for debugging. Its UI/API must not be
published as the customer production interface; deploy Agent Service internally.

## Database security and migration

`0010_agent_run_delegation.sql` was an interrupted, untracked migration. It was
corrected before acceptance application; existing 0001-0009 files were not edited.
It adds run/tenant/base/service bindings, hashed grant records with RLS, a narrowly
scoped capability-to-subject bootstrap function, exact approval candidate binding,
and committed revision receipts. The base revision FK is constrained to the same
project. Grant inserts/updates enforce every run binding. PUBLIC has no grant-table
or bootstrap-function access; runtime has only necessary SELECT/INSERT/UPDATE.
Workers and readonly/auth roles gain no delegation privileges. Worker status
policies are restored unchanged around widening the run status column.

The tests inspect real PostgreSQL runtime roles, grants and RLS. No superuser or
BYPASSRLS privilege is used by application runtime. Only disposable acceptance
owners apply migrations and seed test data.

**Existing authorization gap:** `0003_rbac_rls.sql` policies
`projects_member_read/update`, `project_files_member_read/insert/update/delete`,
and `file_revisions_member_insert` authorize active workspace members.
There is no project viewer/editor separation or per-project ACL; owner/admin/member
membership all permits project source writes. P0 preserves that policy and adds
candidate-creator and exact-approval checks; it does not claim finer write roles.
Runtime SQL credentials remain a trusted backend boundary and must never reach
clients. Inspect deployment migration history before applying 0010: if any copy
was already applied elsewhere, reconcile through a new additive migration rather
than replacing recorded contents/checksums. No persistent history was accessed.

`tmp_patch.py` was inspected as data: an obsolete route-patching script with no
literal credentials found. It was not executed, staged or included in delivery.

## Build adapter and outstanding integration limits

AI_Web requires a nonempty `INTERNAL_SERVICE_TOKEN` for HTTP builds. It uses
`X-Internal-Service-Key`, keeps the configured connect timeout, and applies
`BUILD_SERVICE_READ_TIMEOUT_SECONDS=1080` only to Build Service HTTP requests.
Workspace retains `HTTP_READ_TIMEOUT_SECONDS=30`. Timed-out build creation is
not automatically retried because server execution may still be in progress.
The uncommitted candidate DTO and source-hash algorithm remain unchanged.

Build Service preview endpoints have no AI_Web adapter yet; `/builds` returns no
preview URL. Keep `ENABLE_LOCAL_PREVIEW_RUNNER=false` for untrusted/generated code;
production configuration rejects the host preview runner. No preview integration
or runtime/database verification is inferred from static build success.

The reference Build Service still lacks a global build deadline:
`BUILD_TIMEOUT_SECONDS` is not enforced across the full chain. Its per-step budgets
total about 1020 seconds before overhead, hence the temporary 1080-second client
default. A global deadline, cancellation and idempotent build creation remain
Build Service work. No live Daytona or model calls were made.

## Verification

Workspace: `.venv/Scripts/python -m pytest tests -q` with `RUN_P0`,
`RUN_B05_B06_I03`, `RUN_I02_PROOF`, `RUN_B03_PROOF`, `RUN_B02_PROOF`,
`RUN_DB_INTEGRATION` set to `1`. Docker approval permits only the disposable PG16
fixtures; each fixture removes its own randomly named container. The persistent
development database is never connected. Original checksum guards and DB SQL
acceptance tests run as part of these fixtures.

AI_Web: `.venv/Scripts/python -m pytest tests -q`. Explicit `tests` prevents
collecting unrelated generated preview-app tests under local `state/previews`.
External models, Workspace/Build HTTP and Daytona interactions are mocked.

Final regression results: **136 Workspace tests passed** (all database opt-in
flags enabled, disposable PG16 only); **39 AI_Web tests passed** (mocked services).
Workspace emitted existing test-key-length and Starlette deprecation warnings.
No acceptance tests were skipped in that Workspace run. `git diff --check` passed
in both implementation repositories. One combined shell verification command
stalled without test output; the isolated AI_Web test command completed normally.

Coverage includes issuance/renewal, known-run impersonation, invalid service keys,
cross-tenant/resource bindings, token timing/signature/issuer/audience/scope, grant
and membership revocation, candidate/hash/revision conflicts, user-only explicit
approval and idempotency, graph interrupts/resumption, callbacks, adapter headers,
renewal/no fallback, and HTTP build timeout/token validation.
