# Final integration contract

Status: contract freeze for implementation; no proposed behavior below is implemented by this document.
Date: 2026-12-22. Repository: https://github.com/Anu8hav/WebX-Studio.

## 1. Authority and baselines

This is the shared integration specification. `E` means implemented at the baselines below; `C` means an existing endpoint requires the stated change; `N` means a new proposed endpoint. C/N rows are implementation requirements, not claims about current behavior. Existing behavior is authoritative only where described as E. No worker may silently change these interfaces.

| Codebase | Baseline | Source of truth inspected |
|---|---|---|
| Primary, `feat/backend-api` | `e5858182950b53c346cbf54c1de9bf7cc582e377` | Workspace `app/{main,contracts,delegation_service,service_auth,b06_service,i03_service}.py`; Build `app/{main,models,preview}.py`; frontend API client/contracts |
| Separate AI_Web, `feat/ai-orchestration-final` | `2af227cab6c69ef1ca823beb96e9248618b1e44f` | `app/{main,schemas,graph,store}.py`, `app/adapters/{models,persistence,build_provider}.py` |
| Build readiness, already merged | `4a3042578674b5f62d810f5f8b7f1ffdc748b239` | `docs/BUILD_INTEGRATION_READINESS.md` |

AI_Web root is `D:/projects/Temp_Push/AI_Web`; it remains a separate repository/build context. All primary paths below are relative to `D:/projects/Webx-Studio`.

Read alongside [P0 handoff](P0_INTEGRATION_HANDOFF.md), [Build readiness](BUILD_INTEGRATION_READINESS.md), and AI_Web `P0_INTEGRATION_HANDOFF.md`. The Build readiness handoff describes an older AI baseline: missing token validation and the default 60-second build timeout were already fixed by P0. Current AI build read timeout is 1080 seconds; Workspace read timeout remains 30 seconds. Global build deadlines and remote preview connectivity remain absent.

## 2. Boundaries, authentication and errors

| Symbol | Implemented authentication | Frozen use |
|---|---|---|
| U | Workspace `Authorization: Bearer <user session>`; revocation and active user checks | Browser talks only to Workspace. RLS/current membership plus original run user or candidate creator checks apply to run/candidate controls. |
| L | Workspace HTTP Basic | Legacy `GET /projects` only; add U support. Frontend must not retain Basic credentials. |
| K | `X-Internal-Service-Key` | Workspace/AI shared `INTERNAL_SERVICE_KEY` / `INTERNAL_SERVICE_TOKEN`; Build uses matching `BUILD_SERVICE_INTERNAL_KEY`. Internal network only. |
| D | K plus `X-Delegation: <RS256 JWT>` | AI source reads/candidate writes only; scope and persisted run/JTI/resource bindings required. |
| G | K plus body `run_authorization_grant` | Assignment-bound issuance, run-state access and proposed AI control verification. Never sent to browser. |
| A | AI `X-API-Key` | Existing standalone/debug APIs only; if API_KEY is empty this guard currently permits access. Production requires API_KEY. No customer browser or Workspace dependency on these debug APIs. |

Workspace alone holds the delegation private key. JWT lifetime is at most 300 seconds; issue/renew require active pending/running runs. Refresh rotates once and cannot broaden scope. Capabilities/tokens remain outside prompts, events, graph state, checkpoints, traces and logs; hashes only in Workspace DB. Mixed U and service headers fail. Never introduce a fallback from remote persistence to local source truth.

Existing errors generally use `{"detail": string}`; Workspace validation is sanitized to `Invalid request`. Frozen new APIs use 401 invalid/missing credentials, 403 authenticated forbidden operations, 404 inaccessible/missing resources without revealing tenant existence, 409 invalid state/stale binding/idempotency conflict, 422 invalid DTO, 503 unavailable dependency/configuration. Preserve existing endpoint differences rather than claiming a uniform legacy implementation. Do not relay raw downstream errors or secrets.

JSON uses snake_case, UUID strings for Workspace resource IDs, UTC timestamps and lowercase 64-hex source hashes. Internal Build DTOs currently accept arbitrary string IDs; integrated callers supply Workspace UUIDs. Proposed request models forbid unknown fields. Optional fields are nullable only where stated. No identity, service assignment or committed revision may be chosen by a browser body.

## 3. Implemented endpoint matrix

Workspace defaults to :8000, AI :8001, Build :8002. URLs are configuration, not browser-visible service discovery. Unless noted, existing successful endpoints return HTTP 200.

### Workspace

| Status | Method/path | Auth | Input -> output / current limitation |
|---|---|---|---|
| E | GET `/health`, GET `/ready` | public | Liveness; readiness checks configured DB connections. |
| E | POST `/auth/register` | public | RegisterRequest -> UserProfile; registration does not return a login token. |
| E | POST `/auth/login` | public | LoginRequest -> TokenResponse. |
| E | GET `/auth/me`; POST `/auth/logout` | U | UserProfile; `{ok:true}` respectively. |
| E | POST `/workspaces` | U | CreateWorkspaceRequest -> WorkspaceResponse. |
| E/C | GET `/projects` | L currently | Array of project DB records (`id,workspace_id,created_by,name,description,framework,status,created_at,updated_at`). Add U; no existing frontend title/mode/updatedLabel DTO. |
| E | POST `/projects` | U | CreateProjectRequest -> ProjectResponse, including initial empty snapshot_id/source_revision/source_hash. No idempotency today. |
| E/C | GET `/projects/{project_id}` | U | ProjectResponse; current loader omits snapshot fields, so nullable defaults are returned. Populate current head for reopening. |
| E | PATCH `/projects/{project_id}` | U | UpdateProjectRequest -> ProjectResponse; metadata only, not source. |
| E | POST `/projects/{project_id}/reopen` | U | No body -> `{id,status}`. Does not return files. |
| E | POST `/projects/{project_id}/runs` | U | `{prompt}` (10..12000 chars) -> 202 `{run_id,project_id,workspace_id,base_revision,dispatched}`. Server assigns IDs/base/service. `dispatched:false` is a durable run with failed delivery, not generation success. |
| E | POST `/projects/{project_id}/runs/{run_id}/resume` | U | No body -> 202 `{run_id,dispatched:true}`; rotates assignment proof, redispatches same run. Delivery failure is 503. |
| E/C | GET `/projects/{project_id}/runs/{run_id}` | U | `{run_id,status,base_revision,candidate_id:null|string}`; DB lifecycle only, no plan/progress/events. Extend as specified below. |
| E/C | POST `/projects/{project_id}/runs/{run_id}/cancel` | U | No body -> `{run_id,status:"cancelled"}`; DB status + grant revocation only. Does not notify AI/Build. |
| E | GET `/projects/{project_id}/candidates/{candidate_id}` | U | CandidateInspection; requires candidate creator and current RLS access. |
| E | PATCH `/projects/{project_id}/files` | U only | CommitRevisionRequest with `approved:true` -> CommitRevisionResult. Exact replay returns same committed revision. |
| E | GET `/projects/{project_id}/files?revision_id=...&metadata_only=true[&active_file=...]` | D, read scope | ProjectManifest at delegation-bound base. Not a user source endpoint. |
| E | POST `/projects/{project_id}/files/batch` | D, read scope | BatchFilesRequest -> `{files:ProjectFileContent[]}`. |
| E | POST `/projects/{project_id}/candidates` | U or D, candidate-write scope | CandidateSnapshotPayload -> `{candidate_id}`. Full binding/head checks; remote AI uses D. |
| E | POST `/internal/delegations/issue` | G | `{run_id,scope,run_authorization_grant}` -> DelegationIssueResult. Nonempty refresh_token is rejected. |
| E | POST `/internal/delegations/renew` | K + refresh capability | `{run_id,scope,refresh_token}` -> DelegationIssueResult. Nonempty assignment proof is rejected. |
| E/C | POST `/internal/runs/{run_id}/state` | G | `{run_authorization_grant,status?,candidate_id?,source_hash?}` -> `{status,project_id,base_revision,approvals:ApprovalReceipt[]}`. Current response status is captured BEFORE a requested update; fix to return the persisted resulting status. |

### AI engine (separate codebase)

| Status | Method/path | Auth | Current behavior |
|---|---|---|---|
| E | POST `/internal/runs` | K; verifies assignment with Workspace | AssignedRunRequest -> 202 `{run_id,status}`. Bind credentials in memory; create/restore checkpoint. Workspace status in response is not detailed progress. Existing run handling is not a complete durable dispatch idempotency guarantee. |
| E | POST `/internal/runs/{run_id}/approval` | K + independently held assignment proof | No body -> 202 `{run_id,status:"accepted"}`. Fetch exact Workspace commit receipt before resuming; missing receipt fails. |
| E | GET `/health` | public | Service/model availability response. |
| E | POST `/v1/runs` | A + Idempotency-Key | RunRequest -> 202 RunAcceptedResponse; forbidden in remote mode. |
| E | GET `/v1/runs`; GET `/v1/runs/{run_id}` | A | Run listing; raw stored run including request/state. Not a safe browser projection. |
| E | GET `/v1/runs/{run_id}/events?after=0` | A | SSE `progress` events; event id is sequence; keepalives; closes at AI terminal state. |
| E | POST `/v1/runs/{run_id}/plan-approval` | A | PlanApprovalBody -> `{run_id,status:"resuming"}`; requires awaiting_plan; remote mode revalidates assignment. No Workspace user-facing bridge exists. |
| E | POST `/v1/runs/{run_id}/review` | A | CandidateReviewBody -> resuming; remote positive approval requires already-persisted Workspace receipt. Never commits source. |
| E | POST `/v1/runs/{run_id}/cancel` | A | Requests Workspace cancelled state then cancels task; returns `{run_id,status:"cancelling"}`. No Build cancellation propagation. |
| E | GET `/v1/runs/{run_id}/checkpoint`; POST `/v1/runs/{run_id}/resume`; GET `/v1/runs/{run_id}/traces`; GET `/v1/runs/{run_id}/export.zip` | A | Standalone diagnostics/recovery/export; not customer interfaces. Remote recovery requires Workspace redispatch. |
| E | POST `/v1/runs/{run_id}/preview/start`; GET `.../preview/status`; POST `.../preview/stop`; GET `.../preview`; API proxy beneath `.../preview/api/{path:path}` | A | Host LocalPreviewManager and local HTML/API proxy, NOT Daytona integration. Disable host runner in integrated production. |

Metadata, benchmark and documentation debug endpoints under `/v1` are outside the integration surface. They remain private.

### Build service

| Status | Method/path | Auth | Current behavior |
|---|---|---|---|
| E | GET `/health`; GET `/ready` | public | `{status:"ok",service:"build-service"}`; ready does not prove a live Daytona request succeeds. |
| E/C | POST `/builds` | K | BuildRequest -> synchronous 200 BuildResult. Policy/build failure can be 200 with passed=false. Each call is independent; no operation status/cancel/idempotency endpoints. |
| E/C | POST `/preview/start` | K | `{run_id,files,sandbox_id?:null|string}` -> PreviewMetadata. Reuses active run session; presently lacks candidate/hash binding. |
| E | GET `/preview/status?run_id=...` | K | PreviewMetadata or `{status:"not_started"}`. |
| E | GET `/preview/url?run_id=...` | K | `{preview_url}` or 404; signed on demand, never stored. |
| E | POST `/preview/stop` | K | `{run_id}` -> `{status:"stopped",run_id}`; repeated stop safe. |

Build preview runtime uses disposable SQLite, not the platform PostgreSQL database. Build success does not establish generated database persistence, migration or health success. Those BuildResult fields remain not_run unless actually measured.

## 4. DTO matrix (existing unless explicitly proposed)

Exact nested validators remain in the named source models; this table freezes cross-service field sets. `?` denotes optional/defaulted fields, not permission to invent values.

| DTO | Fields / authority |
|---|---|
| RegisterRequest / LoginRequest | `{email,password,full_name?}` / `{email,password}`; Workspace contracts.py. |
| TokenResponse / UserProfile | `{access_token,token_type,expires_in,user}` / `{id,email,full_name,is_active}`. |
| CreateWorkspaceRequest / WorkspaceResponse | `{name,description?}` / `{id,name,description,owner_id,created_at,updated_at}`. |
| CreateProjectRequest / UpdateProjectRequest | `{workspace_id,name,description?,framework?}` / optional `{name,description,framework}`. Frontend prompt/mode/idempotencyKey payload is incompatible. |
| ProjectResponse | `{id,workspace_id,created_by,name,description,framework,status,created_at,updated_at,snapshot_id?,source_revision?,source_hash?}`. Proposed GET/list populate head fields; UI labels derive from real data. |
| FileManifestEntry / ProjectManifest | `{path,content_hash,size_bytes,language,summary,symbols}` / `{project_id,revision_id,files:FileManifestEntry[],active_file,source_hash}`. |
| BatchFilesRequest / ProjectFileContent | `{revision_id,paths}` / `{path,content,content_hash}`. Existing limits: 25 paths, 240 chars/path, 64 KiB request, 400000-byte response; manifest <=1000 files. |
| RunRequest / AssignedRunRequest | `{project_id,base_revision,prompt,compliance_region?:"auto"}` / same plus `{run_id,run_authorization_grant}`. compliance_region enum: auto/india/europe/both/global. Workspace dispatch currently sends no compliance_region, so auto applies. |
| ArchitectureContract | `{title,summary,audience,design_direction?,pages,entities,api_operations,acceptance_checks,assumptions?,clarifying_questions?,batches?}`; nested schemas and limits in AI app/schemas.py. Supported generated stack: vue-fastapi-postgres; product host remains Next.js. |
| PlanApprovalBody | `{approved,revise?:false,feedback?:null,edited_plan?:null|ArchitectureContract}`. Proposed boundary rejects approved=true with revise=true; approve uses true/false, revise uses false/true, reject uses false/false. |
| CandidateReviewBody | `{approved,request_changes?:false,feedback?:null}`; remote positive approval is receipt verification, not a commit API. |
| EventRecord | `{run_id,sequence,stage,state,message,timestamp,metadata}`; metadata scalar string/int/bool values. Raw existing messages/state are not automatically safe to expose. |
| CandidateSnapshotPayload | `{project_id,base_revision,run_id,source_hash,files:[{path,content}],verification_summary?:{},quality_summary?:{},compliance_profile?:{}}`. Persisted before build; initial summary is not evidence of final verification. |
| CandidateInspection | `{candidate_id,run_id,base_revision,source_hash,files,committed,revision_id:null|string}`; files contain persisted source entries. |
| CommitRevisionRequest | `{project_id,expected_revision,candidate_id,run_id,source_hash,approved:true,approved_by?}`. approved_by is ignored as identity evidence. AI's legacy DTO lacks approved and remote commit_revision deliberately raises; do not revive it. |
| CommitRevisionResult / ApprovalReceipt | `{project_id,revision_id,source_hash,committed:true}` / `{candidate_id,source_hash,base_revision,revision_id}`. |
| DelegationIssueResult | `{token,refresh_token,expires_at,scope,run_id,project_id,workspace_id,base_revision}`; scope subset of project.files.read/project.candidates.write. No commit scope. |
| BuildRequest | `{project_id,run_id,revision_id,source_hash,files,acceptance_checks?:[],compliance_profile?:{},test_profile?:"static_only"}`. revision_id is base metadata, not a committed candidate claim. |
| BuildResult | `{build_id,provider,passed,profile,runtime_build,database_persistence,migration_status,health_status,preview_url,checks,diagnostics,warning}`. Provider enum static/http/daytona; HTTP service currently returns daytona. Diagnostic `{severity,path,line,message}`. /builds preview_url is null. |
| PreviewMetadata | `{status:"running",sandbox_id,port,expires_at}`. expires_at is session expiry, not necessarily signed URL expiry. |

Source hash remains identical in all services: sort by stripped path; hash UTF-8 content with SHA-256; form `{path,content_hash}` entries; JSON encode with ensure_ascii=true, compact separators and sorted keys; SHA-256 that JSON. Do not normalize content or substitute snapshot UUIDs for hashes. Keep DTOs local to separate codebases and enforce parity through contract fixtures, not cross-repository imports.

## 5. Frozen proposed integration surface

All rows in this section are C/N. None are delivered by the freeze. Browser routes use U and recheck current membership; run controls also require original run user. Private controls use K and independently verify server-recorded user commands as described in section 6.

| ID | Status/service | Method/path | Frozen input -> output and dependency |
|---|---|---|---|
| W1 | C Workspace | GET `/projects`; GET `/projects/{project_id}` | Add Bearer listing while retaining legacy Basic; return ProjectResponse records with current head snapshot/hash. No synthetic mode/status fields. |
| W2 | N Workspace | GET `/workspaces` | U -> WorkspaceResponse[] for current memberships, enabling selection without inventing a workspace ID. |
| W3 | N Workspace | GET `/projects/{project_id}/source?revision_id=...`; POST `.../source/batch` | U -> ProjectManifest / `{files:ProjectFileContent[]}`. GET may omit revision_id to resolve head; batch always requires pinned revision_id. Validate snapshot belongs to project; no active AI run/delegation required. Same path/size/hash constraints as delegated reads. |
| W4 | C Workspace | POST `/projects`; POST `/projects/{project_id}/runs` | Require Idempotency-Key (8..128 chars) for integrated calls; project and run creation remain distinct operations. Replay returns original project/run, no second dispatch. Run response adds idempotent_replay bool. |
| W5 | C Workspace | GET `/projects/{project_id}/runs/{run_id}` | Extend DB response to RunView: `{run_id,project_id,status,base_revision,candidate_id,source_hash,revision_id,phase,plan,plan_hash,agent_available,cancellation,preview}`. Nullable unknown fields; status always Workspace authority. No raw AI state. |
| W6 | N Workspace | GET `/projects/{project_id}/runs/{run_id}/events?after=0&limit=100` | U -> `{events:EventRecord[],next_after}`; limit 1..100. Poll JSON rather than adding a browser SSE proxy in this phase. Strip/allowlist metadata and safe messages. |
| A1 | N AI | POST `/internal/runs/{run_id}/view` | K, body `{project_id,base_revision,after?:0,limit?:100}` -> `{project_id,base_revision,phase,plan,plan_hash,candidate_id,source_hash,verification,quality_review,events,next_after}`. Strict allowlist, bounded event page; never raw RunStore request/state or source files. Match supplied project/base to stored run. Workspace authorizes U before calling and validates response bindings. This read does not confer assignment/delegation authority. |
| W7 | N Workspace | POST `/projects/{project_id}/runs/{run_id}/plan-approval` | `{approved,revise,feedback,edited_plan,expected_plan_hash}` + Idempotency-Key -> 202 CommandAck. Strip expected_plan_hash before applying existing AI PlanApprovalBody. A plan decision never commits source. |
| W8 | C Workspace | POST `/projects/{project_id}/runs/{run_id}/cancel` | No body + Idempotency-Key -> 202 CommandAck after atomically setting cancelled and revoking grants; enqueue durable stop command. Repeat returns same command; completed runs conflict. Replaces current DB-only 200 response. |
| W9 | N Workspace | POST `/projects/{project_id}/runs/{run_id}/preview/start`; GET `.../preview/status`; GET `.../preview/url`; POST `.../preview/stop` | Start `{candidate_id,source_hash}` + Idempotency-Key -> 202 CommandAck; stop no body + key -> same. Status -> PreviewView; URL -> `{preview_url}` with no-store. Require exact awaiting-approval candidate or completed receipt. Resolve source server-side; no browser files/sandbox_id. |
| A2 | N AI | POST `/internal/runs/{run_id}/commands` | K, body `{command_id,stop_authorization?:string}` -> 202 `{command_id,run_id,status:"accepted"}`. Fetch and verify Workspace command using AI-held proof before executing; stop-only recovery exception below. Handles plan_approval/cancel/preview_start/preview_stop. Persist dedupe/ack before external effects. |
| W10 | N Workspace | POST `/internal/runs/{run_id}/commands/{command_id}/verify` | K, body exactly one of `{run_authorization_grant}` or `{stop_authorization}` -> ControlCommand. Read-only verification of stored user decision, run/project/base/service bindings and proof hash. Only preview_start may include source under the narrow rule below. Stop proof never returns source. |
| A3 | N AI | POST `/internal/runs/{run_id}/commands/{command_id}/status` | K, body `{project_id,base_revision}` -> `{command_id,run_id,status,error_code,cleanup_status}`; safe status only, matched to recorded command bindings. Workspace reconciles pending commands by poll/retry; it does not retain plaintext assignment grants. |
| A4 | N AI | POST `/internal/runs/{run_id}/preview/status`; POST `.../preview/url` | K, body `{project_id,base_revision,candidate_id,source_hash}` -> PreviewView / `{preview_url}`. Match recorded authorized preview command and exact session binding; query Build status/URL with K. Workspace W9 authorizes the user on each request. URL response uses no-store. No raw files or local-preview fallback. |
| B1 | C Build | POST `/builds` | Keep BuildRequest unchanged. Idempotency-Key identifies operation. First request remains synchronous 200 BuildResult on completion; in-flight replay returns 202 BuildOperation. Final replay returns original result. AI adapter must handle both. |
| B2 | N Build | GET `/builds/operations/{operation_id}`; POST `.../cancel` | K -> BuildOperation. operation_id equals build Idempotency-Key (UUID in integrated calls), distinct from result.build_id. Cancel is repeat-safe and reports cancellation/cleanup status. |
| B3 | C Build | POST `/preview/start` | Extend body with required integrated `{project_id,candidate_id,source_hash}` plus existing run_id/files; Idempotency-Key is the durable preview_start command UUID. Verify hash, bind session to exact candidate, dedupe concurrent/restarted starts. Internal sandbox reattach may only use recorded matching binding. Different binding must replace/clean old session, never silently reuse. |

CommandAck = `{command_id,run_id,status:"pending"|"applied"|"failed",idempotent_replay}`. HTTP 202 means durable receipt, not completed execution. ControlCommand = `{command_id,run_id,project_id,base_revision,kind,payload,created_at}`; no credentials or user-supplied actor field. Plan payload includes expected_plan_hash and PlanApprovalBody. Preview payload identifies exact candidate/hash; AI retrieves persisted candidate source through a verified Workspace projection/authorized retrieval, never arbitrary browser source.

RunView keeps non-null run_id/project_id/status/base_revision and agent_available bool. candidate_id/source_hash/revision_id/phase/plan/plan_hash/preview are nullable; plan uses ArchitectureContract, preview uses PreviewView. cancellation is null or `{command_id,delivery:"pending"|"applied"|"failed",cleanup_status:"pending"|"complete"|"failed"}`. A3 status uses pending/applied/failed; its error_code is nullable and cleanup_status uses the same cleanup enum. Pending includes an operation still executing; applied is only reported after its required effect/cleanup succeeds. Failed cleanup is retryable stop work, not permission to regenerate. All new JSON response fields are required with explicit nulls where unknown.

Preview source retrieval extension to W10: for preview_start only, return `candidate:CandidateInspection` after all command/candidate/current-access checks. This narrowly authorized read works for awaiting_user_approval/completed, where ordinary delegated file access is deliberately prohibited. Do not relax D scope/state checks to implement preview.

PreviewView = `{run_id,candidate_id,source_hash,status,expires_at,error_code}`; status enum not_started/starting/running/stopping/stopped/expired/failed. Browser view excludes sandbox_id, port and service credentials. URLs are transient capability links, never logged or durably stored; status and URL access reauthorize current user. Revocation blocks new URL issuance; existing links remain usable until provider expiry, so keep provider URL lifetime bounded and stop/revoke preview on cancellation. Do not equate session expiry with URL expiry.

BuildOperation = `{operation_id,run_id,status,deadline_at,result:null|BuildResult,cleanup_status}`. Status enum queued/running/completed/failed/cancelled/timed_out. cleanup_status enum pending/complete/failed. completed means verification finished, not passed=true. A timed-out/cancelled operation must not produce a passing result or unblock approval.

## 6. Resolved workflows and transition rules

### Dispatch and recovery

Persist run, idempotency record and dispatch intent atomically in Workspace. Delivery creates a fresh in-memory assignment capability; store its hash only. Failed/restarted delivery rotates proof through the existing verified reassignment path; never persist plaintext grants in an outbox. Dispatch retries keep run_id/project/base immutable. AI must deduplicate an active task, compare request bindings, and restore approved receipts without generation for completed runs. A same-key replay must not rotate or redispatch implicitly; explicit resume/recovery handles that side effect. Expired proof requires verified Workspace redispatch.

### Progress and plan approval

Workspace DB status is lifecycle authority. AI phase/events are orchestration observations. W5/W6 authorize first, then call A1; dependency failure yields agent_available=false and DB state for W5, 503 for events. Never fabricate a completed phase, plan or progress percentage. Frontend polls with backoff and preserves event cursor; browser disconnection does not cancel work.

plan_hash is SHA-256 of canonical JSON for the exact ArchitectureContract shown (sorted keys, compact separators, ensure_ascii=true). W7 records a user decision bound to that hash; AI rejects a changed plan or wrong phase with 409 before resuming. Edited plan must validate against existing ArchitectureContract. Repeated same command returns prior outcome; no duplicate graph resume. Reject maps to cancellation at Workspace, matching existing AI rejection mapping; revise regenerates a plan and new hash. Final revision approval remains a separate action.

### Durable controls and cancellation

Workspace stores validated user commands, idempotency fingerprint and delivery state atomically; a server-side dispatcher retries their IDs. AI A2 receives only an ID and fetches W10 using its independently held assignment proof. A service key plus guessed run/command UUID cannot manufacture a user decision or obtain delegation. Persist command execution acknowledgements separately from graph state; no grant/token persistence. A3 lets Workspace reconcile uncertain delivery instead of issuing a second command.

W8 cancellation first makes Workspace cancelled and revokes delegation, then notifies AI. W10 permits cancellation/preview_stop verification against a matching unexpired assignment-proof hash even if revoked specifically by terminal transition, solely to stop matching work. This exception returns only stop authority; it cannot read source, start preview, renew credentials or resume generation. Reject proofs revoked by reassignment; validate command targets the matching assignment generation. If AI lost proof, Workspace mints a random opaque stop_authorization for delivery, hashes it against command/run/service with a 300-second expiry, and sends it in A2. W10 verifies that hash and stored stop kind; repeated verification is read-only and safe. Retry may rotate this stop proof; plaintext exists only during delivery/AI memory, never in the durable outbox. It cannot authorize any non-stop command. Never redispatch generation for a cancelled run. Implement/tests must cover this recovery path.

AI cancels graph work, calls Build cancellation for its known operation IDs and stops the matching preview. Cancelling an HTTP client/task alone does not cancel Daytona commands. Build must terminate/delete the disposable sandbox, release semaphore/leases and persist cleanup outcome. Workspace remains cancelled while cancellation.delivery/cleanup reports pending or failed; do not report resources cleaned until confirmed. Late events/results never revive cancelled/failed/completed runs. Membership revocation prevents new generation/source access; cleanup remains permitted.

### Build deadline, idempotency and retries

Enforce BUILD_TIMEOUT_SECONDS as one server deadline starting at durable operation acceptance, including queue wait, installs, build, tests and normal finalization. Every step receives min(step budget, remaining global budget). At deadline no further work starts; force sandbox termination and bound cleanup separately, reporting cleanup_pending/failed explicitly. Keep HTTP client timeout longer than the global deadline plus bounded response/cleanup overhead; replace the temporary 1080-second assumption only when the enforced budget is verified.

All mutating proposed browser APIs use Idempotency-Key. Scope by authenticated actor + method + canonical route/project/run; fingerprint validated request including base/plan/candidate/hash. Same key/body returns original resource/command; different body returns 409. Store creation mappings and control receipts durably in Workspace. Exact revision approval replay already has business idempotency and keeps it. AI standalone idempotency is not a substitute for Workspace idempotency.

Build operation key is a UUID generated and durably recorded by AI per run + candidate hash + verification attempt, before POST. Build durably binds it to the canonical BuildRequest. Same key cannot create a second sandbox, even after restart; different fingerprint returns 409. Persist owner/lease/sandbox mapping without source credentials. Reconcile uncertain or abandoned operations before execution; if safe reconciliation is impossible, fail closed and expose failure/cleanup state. Never restart ambiguous work automatically. A deliberate repair/new attempt gets a new key.

Network timeout means outcome unknown: query operation/command status, then replay the same key if needed. Retry bounded transient connection/503 failures with backoff only under this dedupe guarantee. Do not retry validation/auth/conflict failures or a completed failed verification as transport errors. No automatic retries of today's non-idempotent /builds behavior.

### Preview and revision approval

W9 authorizes exact persisted candidate, original user and current membership. Preview starts only for awaiting_user_approval's bound candidate or an exact completed receipt. W10 supplies that immutable source to AI; AI calls Build preview APIs using K. AI currently forgets assignment credentials at terminal state: before completed-run preview, Workspace must perform its existing verified completed-run reassignment/redispatch (receipt recovery only) to restore proof. Expired/lost awaiting-run proof similarly requires verified resume. Reauthorize and bind undelivered preview commands to the new assignment generation; plan commands with stale plan hash still conflict. This is recovery of read/preview authority, never generation delegation for a completed run. Preview is a separate lifecycle and never writes a revision. Preview failures are honest errors; never enable LocalPreviewManager as fallback. TTL cleanup must run without waiting for a later HTTP access, and restart reconciliation must find/delete abandoned sandboxes.

Only U PATCH /projects/{project_id}/files with approved=true commits. Bind candidate creator, run, current membership, awaiting approval, candidate/hash and expected head in one transaction. Never accept AI "approved" as commit authority. After commit, Workspace status is completed and notification failure cannot undo it. AI independently verifies receipt, maps to approved, and can recover via verified redispatch. A completed run never receives new generation delegation. Modification after commit creates a NEW run based on current head; previous runs/receipts remain immutable. Direct editor-save commits are outside this phase; edits must enter the same candidate/review/approval pipeline before persistence is claimed.

### State matrix

| Layer | Existing states/transitions | Frozen constraint/change |
|---|---|---|
| Workspace DB | Created pending; AI dispatch sets running. run_service_state currently allows any active/awaiting state to running/awaiting_user_approval/cancelled/failed; candidate binding required on awaiting. User commit sets completed. | Enforce explicit edges below; service cannot set completed. Return resulting state, not pre-update state. |
| Workspace normal edges | pending -> running; running -> awaiting_user_approval; awaiting_user_approval -> completed via user commit | awaiting -> running only for explicit user request_changes, not arbitrary service restart; clear old candidate binding. |
| Workspace termination | pending/running/awaiting -> cancelled or failed | Terminal states absorbing; exact terminal replay may return receipt but never mutate or issue delegation. Cancellation and commit serialize; winner determines allowed result. |
| AI | queued, planning, awaiting_plan, generating, verifying, repairing, quality_review, awaiting_user_approval; terminal approved/rejected/failed/cancelled. Local mode also awaiting_review. | awaiting_plan is a phase while Workspace stays running. Testing messages may say testing; normalize that observation to verifying. Keep AI phase distinct from DB lifecycle. |
| Plan decisions | awaiting_plan -> planning (revise), generating (approve), rejected (reject) | Validate hash and durable command; rejection yields Workspace cancelled, preserving explicit distinction from committed completion. |
| Candidate decisions | remote awaiting_user_approval -> approved only after receipt; request_changes -> generating; reject -> rejected | Proposed UI uses U revision commit for approve, durable controls for reject/changes if added later. No new candidate review browser endpoint is frozen here; cancellation provides reject, new run provides changed requirements. |
| Build operation (N) | queued -> running -> completed/failed/cancelled/timed_out; queued may cancel/time out | Terminal result immutable. Cleanup tracked independently. |
| Preview | Existing not_started/running; access-triggered expiry deletes session | Proposed starting/running/stopping/stopped/expired/failed with autonomous expiry and exact candidate binding. No DB run-status mutation. |

## 7. Exact ownership and dependencies

Ownership is exclusive, including tests/config/Dockerfiles within each subtree. No agents are launched by this document. No one edits another assignment's paths; coordinator resolves boundary changes first. All new paths below are reservations, not files created by the freeze.

| Assignment | Exclusive write set | Required changes / dependencies / acceptance |
|---|---|---|
| W: Workspace | `backend/workspace-service/**`; new `backend/db/migrations/0011_final_integration.sql`; new `backend/db/tests/final_integration/` | W1-W10, RunView/commands/source DTOs in app/contracts.py, routes in app/main.py, auth/state in service_auth.py/delegation_service.py, lifecycle in b06_service.py/i03_service.py/b03_service.py. Reserve new app/integration_service.py for command ledger/delivery. Do not edit migrations 0001-0010. Depends on A1-A4 DTOs, not their live availability. Tests: tenant denial, stale plan, idempotency races, resulting state, cancellation/commit race, revocation, receipt/stop-only recovery, user-only commits. |
| B: Build | `backend/build-service/**` | B1-B3; app/main.py/models.py/settings.py, runtime_verification.py/sandbox.py/preview.py; reserve app/operations.py and durable operation schema in service-owned storage. Own its Dockerfile/requirements/tests. Depends only on frozen Build DTOs and provider behavior. Tests: queued/running deadline, duplicate concurrent/restarted POST, unknown outcome reconciliation, cancel cleanup, hash-bound preview/restart/TTL. No Workspace DB access or revision logic. |
| A: AI | Entire separate `D:/projects/Temp_Push/AI_Web/**`, excluding .git, local state/checkpoints, secrets and existing stash | A1-A4 in app/main.py/schemas.py; adapters/build_provider.py/models.py/persistence.py; graph.py/store.py/checkpoints.py/settings.py as needed; reserve app/integration_commands.py. Own AI tests, Dockerfile, env example. Dependencies W7-W10 and B1-B3. No cross-repo Python imports. Tests: redacted view, plan hash/command replay, active-task dispatch dedupe, 200/202 build handling, cancellation after grant revocation, receipt recovery, no local fallback/host preview. |
| F: frontend | `frontend/**` | Replace provisional src/lib/api/client.ts/contracts.ts; wire app/page.tsx, app/projects/page.tsx, app/projects/[projectId]/{plan,workspace}/page.tsx and components/project/{home,projects,plan}-screen.tsx, components/workspace/workspace-screen.tsx/code-editor.tsx as needed. Own frontend env/Dockerfile/tests and branding within frontend. Dependencies W1-W9. Preserve approved visuals; read installed Next.js guidance before code. Tests: real DTO parsing, session handling, project/head/source reopening, plan decisions, conflict display, cancellation/preview, approval exactness; lint/type/build/browser checks. No browser service keys, passwords retained after login, or fake success. Bearer session held in memory for initial integration; reload requires login unless a separately reviewed server-cookie design is added. |
| C: coordinator/runtime/evidence | `docs/**`, `README.md`, `CONTEXT.md`, `DATABASE_CONTEXT.md`, root `.env.example`, root `compose.yaml`, root `.dockerignore`, `deploy/**`, `tests/integration/**` | Sole contract editor; root orchestration, service discovery, secret injection, migration runner, integrated smoke/evidence and Azure preparation. Dockerfiles remain with subtree owners. AI build context references separate checkout. Cross-service tests wait for W/A/B; F browser test waits for W. Root branding references updated here; historical evidence remains historical. No live cloud provisioning or persistent DB mutation implied. |

Unlisted shared paths, dependency upgrades and additional migration numbers require coordinator allocation before editing. The separate Build Service worktree is not an implementation target. Existing AI stash and local credentials/state remain untouched. No commits, pushes or branch changes without a later instruction.

Execution order: coordinator distributes this file once; W/B/A can implement against its fixtures with at most three workers. F starts after user APIs/DTO fixtures stabilize, replacing a finished worker. Runtime/evidence stays with coordinator. Budget/quota availability is unknown; do not assume untouched Astra sessions. Workers return changed paths, contract deviations, focused test output and blockers rather than rescanning other services.

## 8. Acceptance and evidence

1. Local mocked contract tests prove exact DTO/auth/state compatibility and failure paths across W/A/B; frontend proves approved design and real API states. No live dependency is needed to pass this gate.
2. Disposable Compose acceptance proves service discovery, migration/RLS, command recovery, source persistence and reopening across restart. Platform PostgreSQL never enters generated sandboxes. Signing key only in Workspace; Agent/Build private; production host preview disabled.
3. Separately authorized/budgeted live proof records generation -> plan decision -> persisted candidate -> actual build -> explicit user commit -> Daytona preview -> reopen -> new modification run, plus cancellation/deadline cleanup. Preview's disposable SQLite cannot count as generated PostgreSQL persistence proof; database acceptance must be measured separately and labeled.
4. Azure readiness requires deployment configuration, secret delivery, migration/rollback and health/runbook validation. This freeze selects no Azure product/tier, creates no resources and asserts no live deployment success.

Historical evidence: Workspace 136 passed including disposable PostgreSQL; AI 39 passed; Build 39 passed. Post-consolidation evidence: Workspace 58 passed, 17 DB tests skipped; Build 39 passed. Neither historical nor mocked results establish full live integrated execution. No tests were rerun for this documentation-only contract freeze.

Known implementation gaps are the C/N rows, command/operation durability and stop-only recovery, autonomous preview cleanup, container configuration and live proof. The existing membership model still permits workspace members to write project source; this freeze does not invent viewer/editor ACLs. These gaps must remain visible until their assigned acceptance checks pass.
