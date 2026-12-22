# QuickNotes Demo Mode

Demo Mode is an explicit deterministic fixture, separate from live AI generation.
Select **Demo Mode — QuickNotes fixture (no inference)** on New project. It creates
a labelled QuickNotes project, shows the fixed architecture for approval, copies
versioned files through the existing one-file candidate pipeline, runs actual Build
Service/Daytona verification, and waits for the authenticated user's exact revision
approval. Use Code to inspect files, Approve this revision to persist them, then
Preview / Start preview. Saved source reopens from the project card.

The fixture provides a Vue 3 notes UI and FastAPI CRUD API with SQLAlchemy and the
psycopg PostgreSQL driver. It includes application-level CRUD tests. It never receives
platform database credentials. The existing Daytona preview explicitly runs isolated
SQLite; no PostgreSQL deployment, migration or persistence proof is claimed by that
preview. `frontend/preview.html` is separately labelled as a browser-memory illustration;
the actual Daytona preview runs Vue and FastAPI.

The versioned prefix `[WEBX_DEMO_QUICKNOTES_V1] ` selects the fixture through the
existing authenticated prompt API. It grants no permissions. Source reads, delegation,
plan hashes, candidate hashes, explicit user approval and preview-source bindings are
unchanged. There is no fallback from provider failure into Demo Mode. Live generation
continues to use the configured provider. Fixture events/traces say no inference.
Custom demo changes require a new project; fixture content is fixed.

## Last provider failure

Run `cc32daa0-7f83-4b89-bc04-3aafff0d59c7`: Supervisor HTTP 200, Architect HTTP 200,
then JSON/schema repair HTTP 200, followed by persisted
`ModelServiceError('Gemini models exhausted; non-Gemini fallback disabled')`.
The malformed response/validation details were not retained. Provider infrastructure
was not changed and no additional LLM requests were made during demo recovery.

## Local verification and private artifacts

Three focused offline tests cover static fixture validation, explicit mode selection,
unchanged live routing, architecture approval, actual candidate persistence adapter
calls, and denial of approval without a Workspace user receipt. Frontend lint,
TypeScript and production build pass.

Actual live acceptance passed on 2026-12-22 (local time):

- Project `5308027d-583c-40a5-9d46-4f3465342f61`.
- Run `03d0d17e-b7ab-4cc6-81d7-a2731849573a`.
- Real Build `daytona-151e2d92350a`: runtime policy, npm install, Vue production
  build, Python dependencies, backend import and backend pytest all passed.
- A dedicated authenticated demo user approved the exact candidate: 13 files.
  Source revision/hash persisted and matched after project reopening.
- Actual owned Daytona preview reached running. Its issued HTTPS URL returned
  QuickNotes HTML. API create/list/edit/reload/delete checks passed against the
  preview origin, using a separate client without any platform bearer credential.
- The demo run recorded zero live provider-request events.
- Build's original domain allowlist did not match the actual account domain;
  private `DAYTONA_PREVIEW_DOMAIN` was set to the observed `daytonaproxy01.net`.
  Strict origin validation remains enabled. The old preview was stopped through
  the authenticated user command pipeline with cleanup confirmed before replacement.

Open http://localhost:13000 and select Demo Mode on New project. The verification
project belongs to its dedicated demo user; private local credentials are in
`.env.mvp.demo-state` if the operator needs to inspect that exact project.
Preview capabilities expire and should be freshly issued through authenticated UI
controls. Neither preview success nor this evidence claims PostgreSQL runtime proof.

`deploy/verify-demo.py` drives a dedicated authenticated demo user through the real
pipeline; its `.env.mvp.demo-state` is ignored and contains private credentials and
an expiring preview capability. Do not print, commit or share it. It leaves its preview
available for inspection; the existing preview TTL/cleanup applies. It performs real
Daytona work and must only be run with user authorization.

## Cloud acceptance (2026-12-22)

The same explicit fixture passed on site-studio-prod through authenticated frontend
proxy APIs. Project `2d726672-0999-4f4e-afc5-0a1d1a455381`, run
`85df292d-68b5-4d14-ab45-612f13293932`: architecture approval, 13-file exact revision
approval, saved-source reopening, real Daytona build, actual preview HTML and note
CRUD passed. A second authenticated tenant could not read the project or source.
Build and preview cleanup both persisted as `complete`. The preview is stopped;
no public preview URL is included. Browser automation was unavailable, so this is
API/HTTP acceptance, not a browser click-through claim.

`deploy/verify-demo.py --base URL --state .env.NAME --cleanup` supports isolated
cloud state. `--live-small` explicitly selects live inference and never falls back
to the fixture. It requires separate authorization/available quota. See the
[final deployment report](FINAL_DEPLOYMENT_REPORT.md) for live-run evidence.

## Existing Azure VM commands

Use the authoritative [Azure preparation runbook](../deploy/AZURE-MVP.md).
It provides the verified secret-free sibling source archive, a separate persistent
`compose.azure.yaml`, private SSH transfer, and guarded fresh/upgrade commands.
Never use local `compose.yaml` for a VM deployment: its PostgreSQL is disposable
tmpfs. Never stop/recreate that database to attach a volume. Existing remote data
and credentials must be inspected and preserved before adoption. This document
does not authorize another acceptance run, provider change or database migration.
