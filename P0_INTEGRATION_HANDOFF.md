# WebX Studio P0 Agent integration

The full cross-repository contract and recovery procedure are documented in
`D:/projects/Webx-Studio/docs/P0_INTEGRATION_HANDOFF.md` in the Workspace repository.
Keep these repositories separate. The customer frontend and Build reference were
not modified.

For integrated operation configure `PERSISTENCE_MODE=remote`,
`WORKSPACE_SERVICE_URL`, `INTERNAL_SERVICE_TOKEN`, `BUILD_PROVIDER=http`,
`BUILD_SERVICE_URL`, `BUILD_SERVICE_READ_TIMEOUT_SECONDS=1080`, and
`ENABLE_LOCAL_PREVIEW_RUNNER=false`. Production also requires `API_KEY`.
The internal token must match Workspace `INTERNAL_SERVICE_KEY` and Build
`BUILD_SERVICE_INTERNAL_KEY`. Never configure Workspace signing keys here.

Workspace dispatches authorized runs to `POST /internal/runs` and notifications
to `POST /internal/runs/{run_id}/approval`, using `X-Internal-Service-Key`.
Run assignment capabilities and delegation/refresh tokens live only in memory.
Their hashes persist only in Workspace. The graph retrieves delegated source,
persists candidates, builds, then pauses at `awaiting_user_approval`. Workspace's
authenticated user commit supplies the only authoritative approval receipt.
Agent Service never commits revisions. Lost in-memory credentials require verified
Workspace redispatch; exact commit receipts recover missed approval notifications.

Local mode and its standalone debug interface remain local/internal only. Remote
mode cannot accept arbitrary `/v1/runs` creation or fall back to local persistence.
Preserve graph checkpoints/RunStore between restarts. Credentials are excluded from
model prompts, checkpoints and tracing metadata; infrastructure must not capture
raw service request headers/bodies.

Remaining Build Service work: preview client integration, a global build deadline,
and idempotent build creation/cancellation. `/builds` does not provide a preview URL.
The 1080-second read timeout is temporary; a timed-out build POST is not retried.
Static verification does not prove runtime or database behavior.

Tests: `.venv/Scripts/python -m pytest tests -q`. External calls are mocked; use
`tests` explicitly to avoid collecting generated applications under `state/previews`.
