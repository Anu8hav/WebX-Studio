# Project removal

Each project card offers **Delete project**. Because no safe permanent-deletion
API exists, confirmation explicitly offers reversible archiving instead. Source,
revision history, application databases and cleanup receipts remain intact.
Successful archiving refreshes the list; **Show archived** reveals projects for
reopening. Blocked requests display the server's actionable reason.

`POST /projects/{project_id}/archive` requires a user session and runs under the
existing runtime identity/RLS. Only the project creator or workspace owner/admin
can archive. A project row lock serializes archiving with generation creation
and preview-start requests, which require an active project.

Archiving blocks active/awaiting generation, unresolved stop/cancel commands,
preview starts without a later confirmed stop, Build rows retaining sandbox
identities, active builds, and application-database provisioning/deletion operations.
Ready application databases remain attached and unchanged. No DELETE or cascade
is executed; existing database deletion triggers and constraints remain intact.

The command ledger is actor-scoped by RLS. Projects with another member's run
history conservatively block archiving because the caller cannot establish that
member's cleanup status. This change does not broaden command visibility.

Verification: three focused acceptance tests passed using a fresh disposable
PostgreSQL container with real roles/RLS. Tests cover authentication, tenant denial,
member permissions, active generation, cleanup, sandbox and app-database blocks,
idempotent archive, preserved source/database association, blocked new generation,
and reopening. Frontend lint, TypeScript and Docker production build pass.

No live inference, provider changes, migration, running-service restart or commit.
Apply through the normal Workspace/frontend rebuild process when ready; the
currently running containers have not been recreated for this change.
