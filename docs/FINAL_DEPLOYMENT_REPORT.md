# Final deployment report

Date: 2026-12-22. Overall result: **PARTIAL**. Private cloud Demo Mode works.
Live generation is blocked by Gemini daily quota. Public HTTPS is not enabled.

## Architecture and service health

VM: `site-studio-prod`, `azureuser@4.240.106.106`, resource group `RG-SITE-STUDIO`.
Release: `~/webx/releases/webx-demo-20261222-01/Webx-Studio`; sibling AI source:
`../Temp_Push/AI_Web`. Compose project `webx-azure`, file `compose.azure.yaml`,
environment `.env.azure`, private configuration `~/webx/shared`.

All five containers run. PostgreSQL is healthy. Workspace `/ready`, AI `/health`,
Build `/health`, frontend `/`, and frontend `/api/workspace/ready` returned HTTP 200
from the cloud network. Workspace readiness confirms database connectivity.
Only frontend port 3000 is published, on VM `127.0.0.1:13000`. PostgreSQL, Workspace,
AI and Build have no published host ports. PostgreSQL, AI and Build use persistent
volumes. Only AI was rebuilt/replaced during recovery, after checking no active
Workspace runs, AI runs or Build operations. Final active Workspace run count: zero.

Access cloud UI through `ssh -N -L 13001:127.0.0.1:13000 azureuser@4.240.106.106`,
then http://localhost:13001. Laptop http://localhost:13000 is separate and untouched.

## Database evidence

The operator confirmed all eleven migrations completed before this recovery.
Read-only checks confirmed six schemas (including public), five application roles
with neither superuser nor BYPASSRLS privileges, 25 RLS-enabled tables and the
0011 integration-command table. Authenticated API acceptance exercised the schema.
No initialization, migration replay, volume deletion, database reset or database
container restart occurred. Applied migration files were not modified.

## Actual cloud Demo acceptance

- Project: `2d726672-0999-4f4e-afc5-0a1d1a455381`.
- Run: `85df292d-68b5-4d14-ab45-612f13293932`.
- Dedicated account registration/login and authenticated project creation passed.
- Explicit `[WEBX_DEMO_QUICKNOTES_V1]` selection generated the fixed architecture.
  Authenticated architecture approval preceded generation.
- Candidate generation produced 13 files. Per-file hashes, exact candidate/source
  hash and base revision were checked before authenticated revision approval.
- Real Daytona build passed `runtime_policy`, `npm_install`, `frontend_build`,
  `python_dependencies`, `backend_import` and `backend_tests`.
- Source persisted; reopening returned the approved revision and matching hash.
- Real Daytona preview reached running. Its HTTPS HTML returned QuickNotes.
  Note creation, listing, editing, another retrieval and deletion passed.
  This proves persistence across API refresh, not across sandbox destruction.
- A separate authenticated tenant received denial reading project metadata/source.
- Preview was stopped through the authenticated pipeline. Build and preview
  persisted cleanup status `complete`; no test sandbox remains pending cleanup.

These are authenticated API and actual HTTP preview checks. Browser automation
host was unavailable; no browser click-through acceptance is claimed. Preview uses
isolated SQLite by the existing runner. Generated source supports PostgreSQL;
generated-application PostgreSQL runtime persistence was not tested.
Private test credentials remain in `~/webx/shared/.env.cloud-demo-state` (0600).
No private credentials or preview URLs are included in Git or this report.

## Live inference and confirmed fix

Confirmed implementation defect: the initial Gemini request omitted the structured
output schema; repair supplied only its first 2,500 characters. The fix supplies
the full schema on both attempts. Validation events distinguish invalid JSON,
schema validation and incomplete/token-limited output. Existing HTTP status,
timeout subtype and duration diagnostics remain. Final errors retain the sanitized
failure cause. Retry bounds, exact one-file batching, checkpoint preservation,
approval gates, provider selection and fallback restrictions remain unchanged.
Hosted Qwen support and inactive Azure support remain available in configuration.

One bounded availability request returned HTTP 200 in 12.57 seconds and valid
Supervisor JSON. Requested model and provider-reported model were both
`gemini-helium`; no hidden mapping or fine-tuned weights are inferred.

One live workflow followed, run `886605bf-1508-41ab-8c03-8a3ff45e3d7a`:

- Supervisor HTTP 200 (6.72 seconds); Architect HTTP 200 (20.70 seconds).
- Valid architecture reached authenticated approval. Coder completed six one-file
  batches, each HTTP 200. The seventh Coder request returned HTTP 429 in 0.43 seconds.
- Persisted router events identify **daily quota exhaustion** and skip retries.
  No schema rejection, authentication error or timeout caused this run's failure.
- Workspace/AI run is failed; disk batch checkpoint is paused with six completed
  batches/files. No reactivation, replay or extra provider request followed.
- Live Testing, Debugger, Code Quality, Build, candidate approval and preview were
  not reached. Their live operation is not claimed. No live sandbox was created.

Smallest next action: wait for the existing provider quota to recover, then authorize
a bounded live continuation/new run through normal approval controls. This recovery
does not switch models/providers, bypass quota, or reactivate terminal runs.
The historical failure's exact malformed response remains unavailable; the new
diagnostics and successful cloud architecture do not retroactively prove its cause.

## Deployment recovery and test evidence

Recursive release permission restriction had made PostgreSQL bind-mounted init
source unreadable. A source-only helper restores script/SQL mode 0644 and migration
directory mode 0755 while leaving secret files and volumes untouched. Archive
preparation normalizes source modes; Git enforces LF for deployment shell scripts.
The fix was applied to source permissions on the existing VM without initialization.

- 20 existing focused AI reliability/routing tests passed.
- 8 diagnostic/schema tests passed, including each of six agents' actual schema.
  External HTTP transports were blocked. Two initial new test failures were a
  test-call signature mistake; corrected before the final passing run.
- One isolated archive test passed: sibling layout, Linux file modes, secret
  exclusion and content/hash verification.
- Linux permission test passed: readable init source, traversable migrations,
  unchanged private secret mode and symlink rejection.
- Changed Python syntax and Git whitespace checks passed.
- Current source secret scan passed: primary 364 files, AI 53 files at scan time.
  Checked private env filenames had no entries in available Git history.
- Recent bounded cloud logs showed no tracebacks, HTTP 5xx or timeout markers.
  Provider quota evidence came from persisted events, not those log counts.

## Git checkpoints

- Primary implementation: `59098b6852a94e1ba8b3c74b33ffc904b6dcdd18`,
  `feat/backend-api`; normal push to origin and remote hash verified.
- AI implementation: `74ef29e0206937169fd6e9bb49c18a584128a518`,
  `feat/ai-orchestration-final`; normal push to target and remote hash verified.
- This report is a subsequent documentation commit. Resolve its exact hash using
  `git log -1 --format=%H -- docs/FINAL_DEPLOYMENT_REPORT.md`.

No merge, force push, unrelated reset or teammate overwrite occurred.

## Security and public access

Shared directory is 0700; runtime environment files are 0600. Workspace, AI and
Build reject unauthenticated protected requests with HTTP 401. Untrusted CORS
origin is denied. Preview URL allowlisting and iframe origin separation remain.
The acceptance preview client never received the platform bearer credential.

Effective Azure NSG permits operator SSH from its existing /32 and retains Azure's
default VNet/load-balancer rules; other Internet ingress is denied. Host UFW is
inactive. Listening application socket is loopback-only. No public DNS label, TLS
certificate or reverse proxy was found. APT metadata refresh confirmed 38 available
security updates. No package upgrades or reboot occurred.

An inactive Nginx frontend-only HTTPS template and explicit gates are documented
in [PUBLIC_HTTPS_READINESS.md](PUBLIC_HTTPS_READINESS.md). Public exposure remains
blocked pending DNS ownership/name, trusted certificate/renewal, credential exposure
review and any required coordinated rotation, update maintenance, and explicit
public-access approval. No credential replacement is claimed; source checks cannot
certify that credentials were never exposed outside Git. No paid infrastructure
was added and no firewall/public listener was opened.

## Reproduction

Read-only health on the VM:

```bash
set -euo pipefail
cd ~/webx/releases/webx-demo-20261222-01/Webx-Studio
bash deploy/cloud-health.sh "$PWD"
bash deploy/cloud-security.sh
```

Focused offline checks on the laptop:

```powershell
Set-Location D:\projects\Webx-Studio
backend/workspace-service/.venv/Scripts/python.exe deploy/test_prepare_deployment.py
Set-Location D:\projects\Temp_Push\AI_Web
.venv/Scripts/python.exe -m pytest tests/test_provider_diagnostics.py tests/test_gemini_only.py tests/test_generation_reliability.py -q
```

A new Demo acceptance uses Daytona credits and requires authorization. It uses the
existing verifier in the Workspace container (copy the versioned file first):

```bash
docker cp deploy/verify-demo.py webx-azure-workspace-1:/tmp/verify-cloud-demo.py
docker exec webx-azure-workspace-1 python -u /tmp/verify-cloud-demo.py \
  --base http://frontend:3000/api/workspace --state /tmp/.env.cloud-demo-state --cleanup
```

Do not add `--live-small` while quota is exhausted. Private state must remain outside
Git. Use the existing authenticated preview-stop workflow for any failed preview
and verify persisted cleanup before another run. Never use volume deletion,
`compose down -v`, prune, migration replay or local PostgreSQL shutdown as recovery.
