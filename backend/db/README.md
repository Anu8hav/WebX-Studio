# Site Studio DB (backend/db)

Scope: PostgreSQL schema artifacts for Site Studio. Original `schema.sql` is preserved byte-for-byte as reference.

## Layout
- `schema.sql` — original pg_dump reference (do **not** rewrite).
- `migrations/0001_baseline.sql` — PG16-compatible baseline derived from `schema.sql` (dump-artifact/PG17-only lines removed; schema/constraints/indexes/relations preserved).
- `migrations/0002_integrity.sql` — integrity hardening (ownership/membership/cross-project/privacy/timestamps/indexes). Transactional; fails on inconsistent existing data.
- `migrations/0003_rbac_rls.sql` — RBAC + RLS (least-privilege roles, workspace isolation, worker scope, identity boundary). Transactional.
- `migrations/0004_privacy.sql` — privacy lifecycle, consent history, scoped export/correction, erasure, retention holds, processor confirmation and restricted audit evidence. Reuses existing tables; transactional.
- `migrations/0005_security_final.sql` — dedicated authentication interface and login-bound, job-level worker authorization. Previous migrations remain unchanged.
- `migrations/0006_backend_integration.sql` — conversation, plan, snapshot and build provenance extension.
- `migrations/0007_backend_integrity.sql` — integrity, manifest and provenance hardening.
- `migrations/0008_application_databases.sql` — generated-application database metadata, dedicated provisioner and build sandbox reference. Additive only.
- `tests/0002_integrity_test.sql` — reproducible positive/negative integrity tests.
- `tests/0003_rbac_rls_test.sql` — RBAC/RLS regression tests using real non-superuser runtime roles.
- `tests/0004_privacy_test.sql` — privacy positive/negative tests under runtime, worker and readonly roles; fixtures roll back.
- `tests/0005_security_final_test.sql` — final credential separation and worker assignment/forgery regressions.
- `tests/0006_backend_integration_test.sql`, `tests/0007_backend_integrity_test.sql`, `tests/0008_application_databases_test.sql` — service and generated-database regression suites.
- `tests/run_acceptance.py` — standard-library runner: fresh PG16, all migrations/suites, checksum checks, 0007→0008 upgrade proof and five concurrent authenticated TCP sessions.

## Prerequisites
- Docker Desktop running.
- PostgreSQL 16 baseline (`postgres:16`).
- Python 3 for the automated acceptance runner (no additional packages).

## Final acceptance (recommended)

```powershell
# From repository root. Also works on macOS/Linux with python3.
python backend/db/tests/run_acceptance.py
```

The runner creates a uniquely named disposable `postgres:16` container, generates
all passwords at runtime, applies migrations `0001`–`0008` with `ON_ERROR_STOP=1`,
and runs **every** `*_test.sql` suite. It then tests five simultaneous TCP sessions:
two runtime connections, two distinct worker logins and one authentication connection.
It verifies transaction-local identity on commit/rollback, pooled-backend reuse,
independent admin flags, forged worker context, and live assignment revocation.
It also upgrades a separate 0007 database with existing project data to 0008.
Original schema and migration `0001`–`0008` LF-canonical checksums are pinned in the runner.
The container is removed on success or failure; logs remain in an isolated directory
under the approved OpenCode temp directory on Windows (system temp on macOS/Linux).
Startup readiness is bounded; test failures are never automatically retried.

### Application database provisioning contract (0008)

`workspace.application_databases` stores one association per project. Database and
role names are unique and immutable; `project_id` is the primary key and a
`RESTRICT` foreign key to `workspace.projects`. Lifecycle is
`pending → provisioning → (ready|failed)`, `ready → deleting → deleted`, with
`failed → provisioning|deleting`. `deleted` is terminal. Project deletion fails
while a non-deleted row exists; a confirmed `deleted` row is removed by the
project-delete trigger. Primary key and unique constraints reject concurrent
duplicate provisioning.

Only `site_studio_app_provisioner` has DML and `secret_ref` access. It has no
`CREATEDB`, `CREATEROLE`, `SUPERUSER` or `BYPASSRLS`. Runtime and readonly roles
can read non-secret columns only; auth and worker keep their existing privileges
and get no new access. Every write is checked by existing membership helpers
using the verified `app.user_id`; there is no platform-admin bypass.

`secret_ref` is an opaque pointer, not a credential. Use values such as
`secret/store/app-a`. Do not store DSNs, passwords, tokens or key material;
the check forbids whitespace and assignment syntax. `build.builds.sandbox_id`
links an opaque sandbox reference to the existing build row. No provisioning
service, real database creation or sandbox lifecycle is implemented here.

### Reproducible preservation checksums

`backend/db/.gitattributes` specifies LF checkout line endings for SQL, Python and
Markdown in this directory. Preservation hashing replaces **only** CRLF bytes with LF
before SHA-256. Spaces, tabs, lone CR bytes, encoding and final newlines remain significant;
SQL is never trimmed or otherwise normalized. Existing working SQL files are not rewritten.

The schema pin comes from `git show HEAD:backend/db/schema.sql` at `21d07d5`.
Pins for preserved migrations `0001`–`0007` come from the reviewed staged-index blobs
(`git show :backend/db/migrations/<file>`); `0008` is pinned from its reviewed new file.
These pins are fixed constants: acceptance hashes each working file, compares against
them, and never derives or refreshes expected values from the files under test.

Canonical SHA-256 values:

| File | CRLF-to-LF SHA-256 |
| --- | --- |
| `schema.sql` | `A3BC5B8D206B0F3EAB2A87DF7DDA65D0FF756CC8550CE1543435BF95B73E0B8F` |
| `0001_baseline.sql` | `8511D639779F33E6549B911A7110C90915119C082EE01756058AF54FF1C4F9A1` |
| `0002_integrity.sql` | `8E59E860B5E40D20650D62774D1913D7EEDB26474DECF7A638FF71C2F956E83A` |
| `0003_rbac_rls.sql` | `BBF705EC8B8E2C653C20EFC1224169A789C2B208BBCE3114FD41B213E5BF6FCD` |
| `0004_privacy.sql` | `10C41D332F95278DB4F6ACB0326888F519F3354AD0F4D0C61615352BA30ACAFE` |
| `0005_security_final.sql` | `0D3BF91ABEBBE8CB0279FC572E26CEEF0F67045AD3136DD61CC9BAD605E226D4` |
| `0006_backend_integration.sql` | `7E5625A407F8ED2DF93802945706D0261E7546A2D00CB3B56754B4519C809D25` |
| `0007_backend_integrity.sql` | `1511FB41F5AE83098A6A35E810C6E55669E135CE81D67A34DF6E65403D9A42B6` |
| `0008_application_databases.sql` | `7D645267C5CF7460472450367C9A2A7246E9F3A4AC109CBA78447229F5C538EC` |

## Reproducible local setup (isolated, disposable)
Run from repo root (`D:\projects\Webx-Studio`). Uses a unique container name and disposable creds/DB; does **not** touch existing containers/DBs.

```powershell
$Name = "sitestudio-pg16-local-$([guid]::NewGuid().ToString('N').Substring(0,8))"
$Pw   = "ph_$([guid]::NewGuid().ToString('N').Substring(0,12))"
docker run -d --name $Name -e POSTGRES_USER=ph1 -e POSTGRES_PASSWORD=$Pw -e POSTGRES_DB=postgres postgres:16
docker exec $Name pg_isready -U ph1 -d postgres

docker exec $Name psql -U ph1 -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE sitestudio;"
Get-Content .\backend\db\migrations\0001_baseline.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0002_integrity.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0003_rbac_rls.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0004_privacy.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
Get-Content .\backend\db\migrations\0005_security_final.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
```

## Verification
```powershell
# object counts
docker exec $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -c "
SELECT 'schemas' kind,count(*)::text n FROM information_schema.schemata WHERE schema_name IN ('build','orchestration','privacy','workspace')
UNION ALL SELECT 'tables',count(*)::text FROM information_schema.tables WHERE table_schema IN ('build','orchestration','privacy','workspace') AND table_type='BASE TABLE'
UNION ALL SELECT 'pks',count(*)::text FROM information_schema.table_constraints WHERE table_schema IN ('build','orchestration','privacy','workspace') AND constraint_type='PRIMARY KEY'
UNION ALL SELECT 'fks',count(*)::text FROM information_schema.table_constraints WHERE table_schema IN ('build','orchestration','privacy','workspace') AND constraint_type='FOREIGN KEY'
UNION ALL SELECT 'uniques',count(*)::text FROM information_schema.table_constraints WHERE table_schema IN ('build','orchestration','privacy','workspace') AND constraint_type='UNIQUE'
ORDER BY kind;"

# integrity tests (positive + negative)
Get-Content .\backend\db\tests\0002_integrity_test.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -

# RBAC/RLS tests (non-superuser roles)
Get-Content .\backend\db\tests\0003_rbac_rls_test.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -

# Privacy controls (non-owner roles; isolated fixtures rolled back)
Get-Content .\backend\db\tests\0004_privacy_test.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -

# Final security controls
Get-Content .\backend\db\tests\0005_security_final_test.sql -Raw | docker exec -i $Name psql -U ph1 -d sitestudio -v ON_ERROR_STOP=1 -f -
```

## Cleanup
```powershell
docker rm -f $Name
```

## Migration notes
- Apply in order: `0001_baseline.sql` -> `0002_integrity.sql` -> `0003_rbac_rls.sql` -> `0004_privacy.sql` -> `0005_security_final.sql`.
- The final identity contract below supersedes Phase 3's direct runtime credential access and status-only worker scope. Missing/malformed/inactive identities fail closed; DB must not be reachable by untrusted clients.
- `0002` runs preflight checks and **aborts** (no silent deletes) if existing data is inconsistent. Fix/backfill reported rows, rerun.
- Backfill guidance (if preflight fails): ensure every workspace has owner membership row (`role='owner'`, same user as `workspaces.owner_id`); ensure project creators / agent run users are workspace members; ensure `builds.run_id` belongs to same project; ensure `deletion_jobs.user_id` matches `privacy_requests.user_id`.
- Original committed schema remains unchanged. Its LF-canonical checksum is `A3BC5B8D206B0F3EAB2A87DF7DDA65D0FF756CC8550CE1543435BF95B73E0B8F`; raw checkout checksums can differ with line endings.

## Final database roles and FastAPI identity contract

No FastAPI application is implemented here. Future integration must enforce this contract:

| Role | Final access |
| --- | --- |
| Migration owner | DDL, provisioning, controlled remediation; never use for application requests. |
| `site_studio_runtime` | Trusted request/dispatcher connections, workspace RLS, privacy entry points. No direct password hash read/write and no auth-function execution. |
| `site_studio_readonly` | Identity-scoped reads, no passwords or mutation entry points. Admin identity can read restricted compliance evidence. |
| `site_studio_auth` | Separate trusted authentication connection pool. Only `app.auth_lookup(email)` and `app.auth_set_password(user_id, encoded_hash)`; no direct table access. |
| `site_studio_worker` | Job-execution privileges. Prefer separately provisioned worker logins inheriting this role; never grant them runtime/auth roles. |

Provision worker logins as restricted `LOGIN INHERIT NOSUPERUSER NOBYPASSRLS
NOCREATEDB NOCREATEROLE IN ROLE site_studio_worker`; provision credentials through
your secret manager, not migration files. The shared `site_studio_worker` login remains
for compatibility, but workers sharing that login share the same assignment identity.
All application roles must own no tables/functions and receive no elevated memberships.
No production passwords are supplied by these migrations.

1. **Authentication:** use a separate auth connection to call `app.auth_lookup(email)`.
   The function returns only the exact active, non-erased account's UUID and encoded
   password hash. Verify it with an established password-hashing library outside SQL.
   Missing, inactive, erased or passwordless accounts return no row. Rate-limit lookups,
   redact hash values and use uniform outward failures. `app.auth_set_password` accepts
   an already encoded hash only after trusted signup/reset authorization. The DB does
   not verify reset tokens or enforce a password algorithm. Never expose this interface
   or pool to ordinary request code or worker processes.
2. **Request identity:** authenticate first, acquire the runtime/readonly connection,
   then begin a transaction. Set **both** settings for every request using bound values:

   ```sql
   BEGIN;
   SELECT set_config('app.user_id', :verified_user_uuid, true);
   SELECT set_config('app.is_platform_admin', :server_authorized_admin_flag, true);
   -- Identity-scoped queries or privacy entry points here.
   COMMIT;
   ```

   The placeholders represent parameters bound by the future driver, not SQL string
   interpolation. Only the authorized admin plane may supply `'true'`. Never derive
   either value from a caller-supplied user ID or claimed role. Roll back every exception
   before returning a connection to the pool. Never use session-level `SET`, a shared
   transaction, or a shared connection concurrently across requests. Clear legacy
   session settings/reset contaminated pools before deploying this contract.
3. **Dispatch:** an active runtime user who belongs to the job's workspace calls
   `app.assign_worker_job('run'|'build', job_uuid, worker_login)`. A platform-admin flag
   does not bypass workspace membership. Only a live job can be assigned, and the
   destination must be a restricted login in the worker role. Runtime cannot insert
   or update `worker_login` directly. Existing jobs are deliberately unassigned after
   migration; dispatch them explicitly before workers can read them.
4. **Worker execution:** connect as the assigned worker's actual database login.
   Begin a transaction and set `app.job_kind` (`run` or `build`) and `app.job_id` with
   transaction-local, bound `set_config` calls. Authorization requires the durable
   job assignment's `worker_login = session_user`, not a client-supplied worker ID.
   Arbitrary user/admin GUCs cannot bypass restrictive worker policies. A run context
   reads only that run/events and its project's files/revisions; a build context reads
   only that build/diagnostics, its linked run/events and the project's files/revisions.
   Other jobs in the same project remain inaccessible. Only the selected job's allowed
   status columns can change; build context cannot update the linked run. Terminal jobs
   lose access, including content reads. Reassignment revokes the previous login's
   access on the next statement under the tested default `READ COMMITTED` isolation.
   Never run workers under the migration owner or a shared elevated backend login.

### Final security limitations

- These roles protect data only within the trusted-service model. Runtime can set
  its identity GUCs; PostgreSQL does not authenticate end users or validate admin claims.
  SQL injection or leaked runtime/auth credentials remains serious. Use parameterized
  queries, separate pools/services, TLS, restrictive network/HBA rules and secret rotation.
- Credential lookup is an exact-account interface, not password verification. The auth
  role can change active-account credentials; backend reset/signup authorization is
  mandatory. Fixture hashes in SQL tests are deliberately invalid placeholders, not
  embedded credentials. Acceptance credentials are randomly generated and disposable.
- Worker assignment grants access to the selected job's whole project source tree,
  which execution needs, not just files named in a prompt. Assignment is not an external
  execution sandbox or queue lease. Quiesce old execution before reassignment; DB revocation
  cannot retract data already read. Worker roles must not also inherit runtime/auth roles.
- Multi-connection tests cover PostgreSQL sessions and transaction-local settings, not
  any particular FastAPI pool library or transaction proxy. Validate pool cleanup and
  retry deadlocks/serialization failures in the eventual service. DB owners, superusers,
  role administrators and host/container administrators remain trusted.
- The privacy operational gaps below still apply. No external deletion, backup purge,
  regulatory certification, frontend change or FastAPI implementation is included.

### Final acceptance result

Verified on fresh isolated PostgreSQL **16.16** with `ON_ERROR_STOP=1`: migrations
`0001`–`0005`, all four SQL suites (`0002`–`0005`), and five simultaneous authenticated
TCP connections passed. Original schema and migration `0001`–`0005` LF-canonical checksums matched.
Cross-workspace denials, dedicated credential access, job-level authorization,
same-project job isolation, assignment revocation, privacy and integrity regressions
all passed. A focused credential scan found no embedded deployment credentials;
SQL fixture hashes are invalid test placeholders. The disposable container was removed.

## Phase 4 controls and operation

These database controls support DPDP/GDPR operations; they do not establish legal compliance.
Every function below is executable only by `site_studio_runtime`. The trusted-backend
transaction-local identity contract above still applies. A platform-admin flag alone
never authorizes an inactive, missing or erased identity.

- **Consent:** `privacy.record_consent(purpose, notice_version, source, granted)` acts
  only on the authenticated subject. Each grant creates a new historical row and
  withdraws any previous current grant for that purpose. Withdrawal closes the
  current grant immediately; repeated withdrawal is harmless. Runtime cannot rewrite
  or delete history directly. Store purpose/source codes and notice versions, not
  personal text. Enforcing consent in downstream processing remains an application duty.
- **Requests:** `privacy.submit_request(type, description)` fixes the subject from
  authenticated identity. `privacy.transition_request(id, status, note)` requires an
  active compliance admin. Lifecycle is `submitted -> under_review -> in_progress ->
  resolved`, with reasoned rejection from review or progress. The first reviewer
  becomes the assignee; only that actor can advance the request or its jobs. Terminal
  requests cannot reopen. Access/correction resolution requires recorded fulfillment.
  Withdrawal resolution requires all grants withdrawn. Planned erasures cannot be
  rejected to hide unfinished jobs. `due_at` tracks a default 30-day deadline, not a
  determination of the applicable jurisdiction's deadline.
- **Access/export:** `privacy.export_personal_data(request_id)` requires an in-progress
  access request owned by the caller. It returns JSON profile (never password hash),
  consent/request history and own memberships. Own project metadata, authored revisions,
  runs, events, builds and diagnostics require **current workspace membership**.
  Compliance admins cannot export another subject's private content. No export payload
  is stored in audit logs.
- **Correction:** `privacy.correct_profile(request_id, email, full_name)` requires an
  in-progress correction request owned by the caller, validates values and records
  fulfillment. Passwords, account activation and arbitrary table updates are not exposed.
- **Erasure planning:** the assigned admin calls `privacy.plan_erasure(request_id)`
  on an in-progress erasure request. It idempotently creates one internal account job
  and a separate job for **every registered processor, including inactive processors**.
  Rerun planning to include newly discovered processors. Workers have no privacy access.
- **Retention:** `privacy.set_retention(job_id, until, reason)` records a lawful hold
  with a nonempty reason. Future holds block internal erasure and processor transitions;
  an expired hold permits execution. An authorized release uses `NULL, NULL`; previous
  retention decisions remain in restricted audit evidence. This is job tracking, not
  an automatic scheduler or a legislated retention schedule. Internal-data holds apply
  across the subject's requests; processor holds apply across requests for that subject
  and processor, so a second request cannot bypass an existing hold.
- **Internal purge:** `privacy.erase_account(account_job_id, review_reference)` requires
  an assigned request and nonempty reference to the operator's shared/unattributed-data
  review. It blocks on owned workspaces, projects attributed to the subject, authored
  revisions, and live subject runs/builds. Transfer/delete owned workspaces; remediate
  shared projects/revisions through an approved process before retrying. Runtime cannot
  rewrite immutable revisions; controlled operator remediation is deliberately required.
  The purge physically deletes subject runs/events, associated builds/diagnostics,
  consents and memberships, clears request descriptions/notes, and removes email/name/
  password from the account. It preserves other users' files. An immutable, inactive
  UUID account stub and minimal compliance evidence remain because existing FKs
  prohibit hard deletion. This is **not anonymization or soft deletion alone**.
- **Processor deletion:** `privacy.advance_processor_deletion(job_id, status, reference)`
  permits `pending/failed -> running -> completed/failed`. Attempts and failure references
  are tracked. Completion requires a nonempty externally obtained confirmation receipt/
  ticket reference and records its timestamp. A request cannot resolve until the internal
  purge and every processor job are complete, including newly registered processors.
  The database does not contact processors or independently verify their receipts.
  Never pass a dispatch acknowledgment as deletion confirmation.
- **Audit/isolation:** consent, request, job and processor mutations are automatically
  logged; exports and corrections have explicit audit events. Logs contain identifiers,
  state and retention/confirmation references, not exported content. Only active
  compliance admins can read job evidence or audit logs. Runtime cannot insert forged
  audit events, update/delete/truncate audit logs, or mutate request/job tables directly.
  Existing append-only triggers remain. Self-service reads never expose other users'
  requests/consents. Privileged DB owners/superusers remain an operational trust boundary.

### Operational compliance gaps

- Authenticate subjects and compliance staff before setting GUCs; never expose DB roles
  to clients. Supply separate backend authorization for the admin plane. Reassignment
  after an assignee leaves requires a controlled operator procedure.
- Establish jurisdiction-specific deadlines, lawful bases, purpose-specific notices,
  consent proof/notice archives, age/guardian rules, grievance handling, identity checks,
  email verification, retention schedules, legal holds and approvals with counsel.
  This migration supplies no deadline alerts or automated retention worker.
- Maintain a complete processor inventory and obtain genuine deletion confirmations.
  Unknown processors, object storage, preview artifacts, external models, logs, caches,
  replicas and backups are not erased by SQL. Track those obligations operationally;
  prevent restored backups from resurrecting erased data.
- Quiesce subject activity before destructive work. Review shared/unattributed personal
  content, detached builds and storage URIs; the DB cannot discover personal text in
  arbitrary documents. Export excludes inaccessible former-workspace content and other
  people's data: an approved, redacted manual access procedure must cover that gap.
  Large exports need application streaming/pagination before production scale.
- Account stubs, request/job records, timestamps, consent audit IDs and audit actor UUIDs
  remain **pseudonymous personal data**. Set justified retention periods, access reviews
  and an approved privileged expiry/remediation process. Legacy free-text audit payloads
  are not retroactively scrubbed. Keep new notes/references free of unnecessary personal
  details. No blanket claim of complete erasure, anonymization or regulatory compliance.
- `0004` aborts rather than silently rewriting legacy duplicate current consents,
  duplicate processor jobs, invalid deadlines, missing completion timestamps or external
  completions lacking evidence. Review/backfill those rows before migration; do not
  invent confirmation evidence.

### Phase 4 verification

Applied `0001`–`0004` on isolated PostgreSQL **16.16**; existing integrity and RBAC
tests passed alongside privacy tests. Permission assertions use actual non-owner
`SET ROLE` identities (not superuser privilege simulation). Cases cover consent history,
withdrawal, cross-user denial, active/missing/malformed identity, assignee authorization,
export/correction, rejected/terminal transitions, retention, atomic erasure blockers,
physical purge, collaborator preservation, account non-reactivation, audit restrictions,
processor retries, inactive/new processors and confirmation-gated completion.
