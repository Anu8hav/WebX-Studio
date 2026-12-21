# Site-Studio — Agent Integration Reconnaissance

> **Source and scope:** Reformatted from the supplied read-only audit, dated 21 December 2026. Findings labelled VERIFIED are source-inspection claims from that audit, not an independent verification by the editor. No runtime tests were rerun. The terminal progress log is omitted; technical findings, repository-relative paths, commit identifiers and conclusions are retained.
>
> **Status note:** This is a pre-I02 snapshot; the findings below describe the audit-time state unless stated otherwise. I02 now implements read-only `GET /projects/{id}/files` and `POST /projects/{id}/files/batch`, with internal-key and delegated-JWT verification, membership/project/run checks, snapshot-pinned SHA-256 verification, and bounded request/response payloads. There is no token-issuing or write endpoint; candidate/commit endpoints and the Build Service remain unimplemented.


## Audit basis

- Skills loaded successfully: Ponytail, Ponytail Audit, Ponytail Review, Caveman.
- Read-only. No files modified. No services/containers started. No migrations run. No live model calls. No generated app executed. No secret values read or printed.
- Status tags: VERIFIED, PARTIAL, PROPOSED, MISSING, UNVERIFIED.
- Severity: P0 blocks integration, P1 required before deployment, P2 improvement/deferred.
- Load assumed: multi-user cloud service. Current code is closer to local prototype.

## 1. Executive summary

- [VERIFIED/P1] Two repositories found: this Site-Studio repository and a separate AI_Web working tree that is not included here.
- [VERIFIED/P1] The AI_Web service is a real LangGraph orchestrator. FastAPI app, six role-specific agents, two human gates, batch generation, static verification, repair loop, JSON/ZIP export. Core graph is at AI_Web/app/graph.py:1173-1240.
- [VERIFIED/P0] Integration contracts were not aligned at audit time. The AI_Web remote adapter called Workspace endpoints that were then missing: /projects/{id}/files, /projects/{id}/files/batch, /projects/{id}/candidates, PATCH /projects/{id}/files (AI_Web/app/adapters/persistence.py:251-296). I02 now supplies the first two read-only routes; candidate/commit routes remain missing.
- [VERIFIED/P0] No Build Service exists in Site-Studio. The AI_Web HTTP build provider posts to POST /builds (AI_Web/app/adapters/build_provider.py:95-120), but there is no implementation in this repository to receive it.
- [VERIFIED/P0] Daytona provider is a stub. AI_Web/app/adapters/build_provider.py:136-156 raises “not present”.
- [VERIFIED/P0] Local preview executes generated backend code. AI_Web/app/preview_runtime.py:1-15 marks it dev-only; default enabled outside production via ENABLE_LOCAL_PREVIEW_RUNNER (AI_Web/app/settings.py:130-137). Not safe for shared cloud execution.
- [VERIFIED/P1] Ollama is hardcoded as a direct HTTP client, not via LangChain. Default http://localhost:11434 (AI_Web/app/settings.py:19-29,80-94), direct POST /api/chat (AI_Web/app/model.py:100-131).
- [VERIFIED/P1] Gemini is direct HTTP too. AI_Web/app/llm_router.py:213-240, with fallback chain and redaction-aware error handling.
- [VERIFED/P1] PostgreSQL schema is much more complete than Workspace APIs. Migrations 0001–0008 define runs, messages, plans, snapshots, builds, diagnostics, app DB metadata, sandbox ID, RLS and roles. Workspace service exposes only a small subset.
- [VERIFIED/P1] Frontend is still state-driven prototype. Active WebX flow fakes AI/chat/build/preview (WebxApp.tsx:229-235,597-627,638-760). Legacy API client covers only list/create/provisional approve (frontend/src/lib/api/client.ts:45-72).
- [VERIFIED/P1] Deployment artifacts missing. No Dockerfile or Compose in either working tree, despite AI_Web README references.
- [PROPOSED/P1] Minimum viable path: adapt AI_Web at the provider/adapter boundary. Preserve LangGraph graph, prompts, state and RLS/migrations. Add small Workspace/BFF contracts and one model gateway. Do not rewrite either service.
Verdict: not production-integration-ready. Contract-ready for a focused integration phase.

## 2. Repository and Git status (at audit time)


### A. Site-Studio


| Item | Evidence |
| --- | --- |
| Root | Current Site-Studio workspace |
| Branch | feat/backend-api, tracking origin/feat/backend-api |
| HEAD | 25d6f78519f0f209f84b4ff86e621de18b9c9969 |
| Working tree | ?? backend/workspace-service/tests/conftest.py; otherwise clean |
| Top-level | backend/, frontend/, docs/, design-refernces/, AGENTS.md, AGENT-SKILL-GUIDE.md, CONTEXT.md, DATABASE_CONTEXT.md |
| Backend | backend/db/migrations/, backend/db/tests/, backend/workspace-service/app/, tests/ |
| Frontend | frontend/src/app/, src/components/webx/, src/lib/api/, package.json, package-lock.json, next.config.ts, frontend/AGENTS.md |
| AGENTS files | AGENTS.md, frontend/AGENTS.md |
| Docs | README.md, CONTEXT.md, DATABASE_CONTEXT.md, docs/DEVELOPMENT_HANDOFF.md, docs/FRONTEND_STATUS.md, docs/WEBX_MIGRATION_REPORT.md |
| Manifests | backend/workspace-service/requirements.txt, frontend/package.json |
| Lockfiles | frontend/package-lock.json; no backend lockfile found |
| Docker | No Dockerfile or Compose found |

- [VERIFIED/P2] Root instructions require reading AGENT-SKILL-GUIDE.md and CONTEXT.md; complied. Frontend AGENTS states Next.js is non-standard and to read local docs before writing code; no frontend code was written.

### B. AI_Web agent service


| Item | Evidence |
| --- | --- |
| Root | Separate AI_Web working tree (not included in this repository) |
| Branch | main, tracking origin/main |
| HEAD | c2877dc9b3b087f20603d01f1af32d46021ff17d |
| Working tree |  D .env.example; no source modifications |
| Top-level | app/, tests/, benchmark/, checkpoints/, state/, .venv/, .env, README.md, requirements.txt, run_local.py |
| AGENTS files | None found |
| Docs | README.md:1-80; references docs/ that are absent in working tree |
| Manifest | requirements.txt |
| Lockfile | Missing |
| Env template | .env.example tracked but deleted locally |
| Docker | No Dockerfile or Compose found despite README references |

- [VERIFIED/P1] Agent-service identity confirmed by README title “Site Studio Agent Orchestrator” (AI_Web/README.md:1-3) and commit metadata.
- [VERIFIED/P2] Do not treat uncommitted local files as GitHub state. AI_Web .env.example deletion and Site-Studio conftest.py are local worktree facts only.

## 3. AI_Web implementation overview


### Runtime surface

- [VERIFIED/P1] Entry point: create_app() at AI_Web/app/main.py:77-81; module singleton at main.py:710; launcher run_local.py:35-66.
- [VERIFIED/P1] Lifespan startup: main.py:188-226 creates state dirs, validates settings, creates RunStore/checkpoints/persistence/build/tracer/preview/model, compiles graph with AsyncSqliteSaver, resumes recoverable runs.
- [VERIFIED/P1] Shutdown: main.py:228-234 cancels tasks and stops previews.
- [VERIFIED/P1] Internal auth: X-API-Key, constant-time compare, optional in dev, required in production (main.py:85-87; settings.py:162-165).
- [VERIFIED/P1] Concurrency: in-process task registry, max 4 runs/process default (settings.py:122-124), 409/429 behavior (main.py:174-180), 1800s active timeout (settings.py:126-128).
- [VERIFIED/P1] Routes: main.py:245-686. Includes /health, /v1/integration/health, /v1/meta, /v1/docs, /v1/benchmark/tasks, /v1/runs, /v1/runs/{run_id}, /events, /plan-approval, /review, /cancel, /checkpoint, /resume, /traces, /export.zip, /preview/start|status|stop, preview proxy.

### Module inventory


| File path | Responsibility | Dependencies | Integration relevance |
| --- | --- | --- | --- |
| AI_Web/app/main.py | FastAPI factory, routes, task lifecycle, auth, SSE, preview/export APIs | FastAPI, asyncio, graph, stores/adapters | Primary boundary for integration |
| AI_Web/app/graph.py | LangGraph state/nodes/edges, six agents, human gates, repair routing | LangGraph, Pydantic schemas, prompts, model router, verification | Must preserve |
| AI_Web/app/schemas.py | Strict request/response and generation schemas | Pydantic | Contract source |
| AI_Web/app/settings.py | Env config, defaults, validation, paths | stdlib, dotenv | Model/provider/persistence switches |
| AI_Web/app/model.py | Direct Ollama /api/chat structured client | httpx, Pydantic | Replaceable model adapter |
| AI_Web/app/llm_router.py | Gemini client, retries, cooldown, fallback to Ollama | httpx, Pydantic | Replaceable model gateway |
| AI_Web/app/prompts.py | Six agent prompts and global rules | stdlib | Preserve unchanged |
| AI_Web/app/compliance.py | Region/profile prompt overlay and prompt regex | stdlib | Relevant to generated-app policy |
| AI_Web/app/policy.py | Path, script, dependency allowlists | stdlib | Security boundary |
| AI_Web/app/verification.py | Static/AST/regex verification | ast, re, stdlib | Static only; not runtime build |
| AI_Web/app/store.py | SQLite runs/events/idempotency | sqlite3, WAL | Local persistence; conflicts with Postgres ownership |
| AI_Web/app/checkpoints.py | Per-run JSON batch checkpoints | json, atomic writes | Needed for batch resume; keep separate from source truth |
| AI_Web/app/zip_export.py | UTF-8 ZIP export | zipfile | Export contract |
| AI_Web/app/preview_runtime.py | Local generated-backend subprocess and HTTP proxy | subprocess, httpx, SQLAlchemy-style URL config | Cloud unsafe; disable outside dev |
| AI_Web/app/adapters/persistence.py | Local and remote persistence clients | httpx, Pydantic | Remote contract provisional |
| AI_Web/app/adapters/build_provider.py | Static/HTTP/Daytona build adapters | httpx, Pydantic | HTTP client usable only after Build Service exists |
| AI_Web/app/adapters/tracing.py | Redacted LangSmith span export | httpx, logging | Optional observability |
| AI_Web/app/adapters/models.py | Adapter DTOs | Pydantic | Contract source |
| AI_Web/tests/test_orchestration.py | Fake-model orchestration tests | pytest/unittest, TestClient | Safe base for later tests |
| AI_Web/run_local.py | Python gate, Ollama probe, uvicorn launcher | stdlib, uvicorn | Local dev only |

- [VERIFIED/P1] Missing artifacts: docs/, requirements-dev.txt, .env.example, Dockerfile, Compose files.

## 4. Exact agent execution graph


### State schema

- [VERIFIED/P1] AgentState(TypedDict, total=False) at AI_Web/app/graph.py:235-262.
Fields: run_id, project_id, base_revision, prompt, stack, compliance_profile, status, supervisor_summary, clarifying_questions, plan, plan_approved, plan_revise, candidate, source_hash, approved_source_hash, build_id, completed_batches, checkpoint_file, verification, manual_checks, quality_review, repair_count, review_approved, review_revise, feedback, error_category, export_eligible.
Graph compiled with checkpointer at graph.py:1240; resumed with Command(resume=decision) at graph.py:1243-1247.

### Nodes and edges

- [VERIFIED/P1] Nodes: graph.py:1173-1182. Edges: graph.py:1184-1239.

### Retry, loops, termination

- [VERIFIED/P1] Repair limit: MAX_REPAIRS capped at 2 (AI_Web/app/settings.py:119-121). Increment only in debugger (graph.py:964).
- [VERIFIED/P1] Debugger escalation: retry 1 uses Ollama; retry ≥2 uses Gemini (graph.py:964-965,1010).
- [VERIFIED/P1] Human loops: plan revise loops to architect (graph.py:1188-1197), candidate revise loops to generator (graph.py:1234-1238). No hard cap found.
- [VERIFIED/P1] Runtime timeout: MAX_RUN_DURATION_SECONDS default 1800, per active invocation (main.py:110-134; settings.py:126-128). Human gate wait is outside one invocation.
- [VERIFIED/P2] Dead branch: debugger’s stop branch requires status == "failed" (graph.py:1229-1233), but debugger sets status="verifying" (graph.py:1036-1043). In practice it routes back to tester.

### Agent map


| Agent | Input | Output | Model/provider | Prompt | Tools | State read/written | Graph position | Failure behavior | External exec | Local FS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Supervisor | prompt, compliance profile | supervisor_summary, clarifying_questions, status planning | Ollama role supervisor (model.py:28) | prompts.py:24-58 | None | Reads prompt/profile; writes summary/questions/status | First node (graph.py:510-542) | Model error bubbles to run failed (main.py:156-170) | No | No |
| Architect | prompt, stack, supervisor output, compliance, optional prior plan/feedback | plan, status awaiting_plan | Ollama role architecture (model.py:29) | prompts.py:60-132 | None | Writes plan/flags | After supervisor; Gate 1 loop (graph.py:544-618) | Schema/HTTP failure bubbles; invalid batches fall back | No | No |
| Coding/generator | plan, prompt, profile, candidate, feedback, completed batches | candidate, completed_batches, checkpoint_file, status verifying | Gemini coding → fallback → Ollama (llm_router.py:429-505) | prompts.py:134-227 | None | Reads plan/candidate/feedback; writes candidate/hashes | After plan approval; Gate 2 revise path (graph.py:672-873) | Batch failure marks checkpoint paused and re-raises | No direct build | Writes checkpoints/<run_id>.json |
| Testing | candidate, acceptance checks, profile, verification | verification, source_hash, build_id, manual_checks | Static verifier + Ollama role testing (model.py:32) | prompts.py:229-254 | BuildProvider | Writes verification/build fields/status | After generator (graph.py:875-960) | Failed static checks route to debugger | Static default; HTTP provider optional | No code execution by default |
| Debugging | failed checks, blocking findings, failing files, repair count | merged candidate patches, new hash, repair_count+1 | Ollama role debugging; Gemini on retry ≥2 (model.py:31) | prompts.py:256-294 | None | Writes candidate/hash/repair_count/status | Only after failed test/quality (graph.py:962-1043) | Budget exhausted routes to stop_failed | No direct code execution | Writes checkpoint debug_retry_N |
| Code quality | plan, profile, truncated candidate excerpts, verification | quality_review, status awaiting_review/repairing | Ollama role code_quality (model.py:33) | prompts.py:296-327 | None | Writes quality findings/status | After successful verification (graph.py:1045-1102) | Blocking finding → debugger or fail | No | Read-only excerpts |

- [VERIFIED/P1] Human gates are not agents. plan_approval and candidate_review use LangGraph interrupt (graph.py:607-670,1104-1156).
- [VERIFIED/P1] ZIP eligibility: requires approved run, source hash match, and export_eligible (main.py:543-577). With static provider, runtime_build="not_run" (build_provider.py:50-63), so runtime build eligibility is false.

## 5. Model-provider architecture


### Ollama

- [VERIFIED/P1] Instantiation: OllamaStructuredModel (AI_Web/app/model.py:54-188), created by HybridLLMRouter (llm_router.py:120-124).
- [VERIFIED/P1] Transport: direct httpx.AsyncClient.post(f"{ollama_base_url}/api/chat") (model.py:100-131). No ChatOllama, no LangChain, no tool-calling.
- [VERIFIED/P1] Defaults: OLLAMA_BASE_URL=http://localhost:11434, LOCAL_MODEL/OLLAMA_MODEL=qwen2.5-coder:7b (settings.py:19-29,80-94).
- [VERIFIED/P1] Structured output: Ollama format=<Pydantic JSON schema> (model.py:86-97), fence stripping and schema validation (model.py:41-51,152-180). One schema repair attempt.
- [VERIFIED/P1] Context/output: OLLAMA_NUM_CTX default 8192, minimum 2048 (settings.py:89-91,176-177). No explicit max-output-token setting found.
- [VERIFIED/P2] Quantization/fine-tune: no evidence of fine-tuning or custom weights. Model string is standard Ollama tag. Quantization level UNVERIFIED.
- [VERIFIED/P1] Startup probe: GET /api/tags, 2.5s timeout (run_local.py:15-32).

### Gemini

- [VERIFIED/P1] Transport: direct POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent (llm_router.py:213-240).
- [VERIFIED/P1] JSON mode: responseMimeType="application/json" (llm_router.py:226-234).
- [VERIFIED/P1] Resilience: cooldown lock, 429 parsing, daily-quota fast fail, transient 5xx retry, non-JSON retry, fallback chain (llm_router.py:41-83,296-505).
- [VERIFIED/P2] Model IDs: defaults gemini-helium and gemini-3.5-flash-lite (settings.py:100-107). Availability UNVERIFIED; no live calls made.

### Remote Qwen feasibility

- [VERIFIED/P1] Feasible without LangGraph rewrite. Graph depends on small provider methods through _invoke_with_progress (graph.py:276-327). Model clients are isolated in model.py and llm_router.py.
- [PARTIAL/P1] Not a drop-in URL change. Ollama format=<schema> differs from OpenAI response_format. Need one structured-output adapter preserving JSON schema validation and role temperatures.
- [VERIFIED/P1] No tool-calling dependency. Tool use would be new behavior, not migration.

### Smallest provider abstraction [PROPOSED/P1]

Keep HybridLLMRouter. Add one sibling structured client implementing the same generate(schema, messages, role) shape:
- Ollama client: existing app/model.py.
- OpenAI-compatible client: configurable base URL, API key env name, model name, response_format, timeout.
- Gemini client: existing app/llm_router.py.
No graph changes. No prompt changes. No new framework.

### Can agent service run without local pieces?


| Missing item | Verdict |
| --- | --- |
| Ollama installed locally | YES, if OLLAMA_BASE_URL points to remote Ollama-compatible endpoint or OpenAI-compatible adapter is added |
| GPU | YES, CPU orchestration only; inference remote |
| Local developer machine | YES, if remote model/build/workspace URLs configured |
| Local model weights | YES, same condition |
| Existing code as-is | NO, current defaults use localhost Ollama and local SQLite/checkpoints |


## 6. Cloud deployment feasibility


### Current state

- [VERIFIED/P1] No Dockerfile/Compose in either repo.
- [VERIFIED/P1] AI_Web health exists (main.py:245-264); integration health (main.py:266-284). No separate readiness semantics for model/build/persistence.
- [VERIFIED/P1] Workspace health/readiness exists (main.py:127-139).
- [VERIFIED/P1] AI_Web binds localhost by default (settings.py:37-39).
- [VERIFIED/P1] AI_Web has no CORS middleware. Cross-origin browser calls need same-origin gateway/proxy.
- [VERIFIED/P1] AI_Web uses local SQLite WAL, JSON checkpoints, local preview dirs (settings.py:151-160, main.py:191-221).
- [VERIFIED/P1] In-process task state and SQLite WAL are single-node only.
- [VERIFIED/P1] API key is shared static key, not user identity/RBAC (main.py:85-87).
- [VERIFIED/P1] Production requires API_KEY (settings.py:162-165).
- [PARTIAL/P1] Logging: stdlib logging; optional redacted LangSmith export (adapters/tracing.py:145-178). No metrics/structured request IDs.
- [VERIFIED/P1] Dependency reproducibility weak: ranges only, no lockfile.

### Azure Container App feasibility [PROPOSED/P1]

Possible after changes:
1. Build container image from AI_Web.
2. Set APP_ENV=production, API_KEY, remote model URL/key, workspace URL, build URL, internal token.
3. Disable ENABLE_LOCAL_PREVIEW_RUNNER.
4. Mount persistent volume or move run/checkpoint state to Postgres-compatible storage before multi-replica use.
5. Put agent and workspace behind gateway; no browser CORS to internal services.
6. Use managed secret store for keys and secret_ref-style references.
- [VERIFIED/P0] Not deployable as-is to multi-replica Azure Container Apps because task registry, SQLite checkpoints, preview subprocess and local files are process-local.

### Proposed topology [PROPOSED/P1]

Next.js frontend
  -> Edge/BFF (user auth, CORS, SSE proxy)
     -> Workspace Service (Postgres authoritative source, user identity, RLS)
     -> Agent Service (CPU, graph only)
        -> Model Gateway (hosted Qwen endpoint)
        -> Gemini API
        -> Build Service (Daytona/sandbox lifecycle)
           -> generated-app DB secrets via secret store

## 7. Persistence compatibility matrix


| Agent expectation | Existing Workspace endpoint or DB feature | Status | Required change | Responsible service |
| --- | --- | --- | --- | --- |
| Store run record | orchestration.agent_runs exists (0001:145-156) | PARTIAL | Add run create/get/list API | Workspace |
| Store run events / SSE replay | orchestration.run_events exists (0001:163-169) | PARTIAL | Add event append/read API | Workspace |
| Idempotent run creation | Agent local idempotency table (app/store.py:24-77) | MISSING | Add workspace idempotency key + unique constraint or gateway-level idempotency | Workspace/Gateway |
| Get project manifest | workspace.project_files, file_revisions, project_snapshots exist; no endpoint | MISSING | Implement GET /projects/{id}/files contract | Workspace |
| Batch file content | No file download endpoint | MISSING | Implement POST /projects/{id}/files/batch | Workspace |
| Save candidate snapshot | workspace.project_snapshots exists (0006:37-52) | PARTIAL | Implement candidate snapshot endpoint mapped to snapshot manifest | Workspace |
| Commit approved revision | save_sources, approve_plan, manifest validation exist as library proof (b03_service.py:44-225) | PARTIAL | Expose authenticated commit endpoint with expected revision and conflict handling | Workspace |
| Conversation storage | orchestration.project_messages exists (0006:5-18) | PARTIAL | Add message append/read endpoint | Workspace |
| Plan storage/approval | orchestration.project_plans exists (0006:20-35) | PARTIAL | Add plan read/approve endpoints | Workspace |
| Build record | build.builds exists (0001:96-107) | PARTIAL | Build Service must create/update build rows | Build Service |
| Diagnostics | build.build_diagnostics exists (0001:63-75) | PARTIAL | Build Service must write diagnostics | Build Service |
| Agent graph checkpoint | No Postgres table; agent uses state/checkpoints.sqlite and checkpoints/<run>.json | PARTIAL | Keep separate checkpoint store or map into agent_runs.graph_state; do not duplicate source files | Agent/Workspace |
| Generated-app DB metadata | workspace.application_databases exists (0008:17-43) | PARTIAL | Add provisioning/status API; no service implementation | Build/Provisioner |
| Sandbox ID | build.builds.sandbox_id exists (0008:117-125) | PARTIAL | Build Service writes/updates sandbox ID | Build Service |
| Reopen generated app after sandbox removal | No restore API; B02 proof only test fixture (source_fixture_b02.py) | MISSING | Restore from source revisions/snapshot and reprovision sandbox | Workspace/Build |
| Disable local persistence | PERSISTENCE_MODE=remote still keeps local SQLite/checkpoints (main.py:193-221) | MISSING | Add no-local or Postgres-backed checkpoint mode | Agent |

- [VERIFIED/P0] Remote persistence is contract-only. Adapter comments call paths provisional (persistence.py:185-192). save_candidate_snapshot and commit_revision exist in adapter (persistence.py:279-296) but are not wired into graph flow.
- [VERIFIED/P0] Do not duplicate Postgres project files into SQLite. Keep SQLite only for LangGraph checkpoints if needed; source truth stays in Postgres.

## 8. API compatibility matrix


### AI_Web outbound HTTP inventory


| Caller | Method + route | Request JSON | Response JSON | Auth | Error | Timeout/retry | Site-Studio status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| run_local.py:15-32 | GET {OLLAMA_BASE_URL}/api/tags | none | model list | none | caught, status string | 2.5s, no retry | External model dependency |
| app/model.py:66-180 | POST {OLLAMA_BASE_URL}/api/chat | model, stream, think, keep_alive, format, options, messages | Ollama chat JSON | optional Bearer | ModelServiceError | 180s default; 3 transient retries; one schema repair | External model dependency |
| app/llm_router.py:213-240 | POST Gemini :generateContent | systemInstruction, contents, generationConfig | Gemini candidates | x-goog-api-key | retry/fallback | 180s; cooldown; max 2 retries | External provider |
| adapters/persistence.py:251-261 | GET {WORKSPACE}/projects/{id}/files | query revision_id, metadata_only, optional active_file | ProjectManifest | optional X-Internal-Service-Key | PersistenceError | 5s connect/30s read; no retry | MISSING endpoint |
| adapters/persistence.py:263-277 | POST {WORKSPACE}/projects/{id}/files/batch | {revision_id, paths} | {files:[...]} | same | same | same | MISSING endpoint |
| adapters/persistence.py:279-288 | POST {WORKSPACE}/projects/{id}/candidates | CandidateSnapshotPayload | {candidate_id} | same | same | same | MISSING endpoint |
| adapters/persistence.py:290-296 | PATCH {WORKSPACE}/projects/{id}/files | CommitRevisionRequest | CommitRevisionResult | same; 409 conflict | same | same | MISSING endpoint |
| adapters/persistence.py:298-299 | GET {WORKSPACE}/health | none | object | same | PersistenceError | same | MATCHES main.py:127-129 |
| adapters/build_provider.py:95-120 | POST {BUILD}/builds | BuildRequest | BuildResult | optional X-Internal-Service-Key | BuildProviderError | max(read,60s); no retry | MISSING service |
| adapters/build_provider.py:122-133 | GET {BUILD}/health | none | object | same | BuildProviderError | same | MISSING service |
| adapters/tracing.py:145-178 | POST {LANGSMITH}/runs | redacted spans | 2xx accepted | x-api-key | never raises | 5s, no retry | External observability |
| preview_runtime.py:365-451 | GET http://127.0.0.1:{port}/health | none | 200 | none | preview error | 0.35s polling; status probe 2s | Local preview only |
| preview_runtime.py:426-488 | proxy {METHOD} /health, /api/{sub_path} | raw body/query/content-type | upstream response | inbound key only | 502 on failure | 15s | Local preview only |


### Workspace actual API

- [VERIFIED/P1] Webx-Studio/backend/workspace-service/app/main.py:
- GET /health — liveness.
- GET /ready — DB config/connectivity.
- GET /projects — Basic auth, DB-backed project list.
- /docs, /openapi.json — generated docs.
No POST/PATCH routes. CORS allows only GET and Authorization header (main.py:37-42).

### Mismatches

- [VERIFIED/P0] Paths missing: all file/candidate/commit endpoints.
- [VERIFIED/P0] Payloads were missing at audit time. I02 adds strict Pydantic DTOs for the read-only Workspace routes; write/build DTOs remain future work (AI_Web/app/adapters/models.py).
- [VERIFIED/P0] Internal auth missing: Agent sends X-Internal-Service-Key; Workspace has no internal-token dependency. Workspace uses user Basic auth only.
- [VERIFIED/P0] Build Service missing: no /builds.
- [VERIFIED/P1] Auth model mismatch: Agent passes caller-supplied project_id; Workspace ownership is user/workspace/RLS-based. No identity propagation from end user to agent.
- [VERIFIED/P1] Data ownership violation risk: remote adapter writes candidate/commit state directly. Workspace must own writes under verified identity.
- [VERIFIED/P1] Circular dependency risk: if Workspace synchronously calls Agent and Agent calls Workspace for files/commit, both services block. Use async jobs/events.
- [VERIFIED/P1] Frontend contract mismatch: frontend expects ProjectSummary[] and no auth header (client.ts:45-72); Workspace returns DB columns and requires Basic auth (main.py:48-58,142-179).

### Recommendation [PROPOSED/P1]

Adapt the AI_Web service to Small Workspace/BFF contracts. Do not extend frontend directly against Agent internals. Keep one gateway for browser auth, CORS and SSE. Workspace remains authoritative for project data. Agent adapter should send internal token plus verified user_id/workspace scope from gateway.

## 9. Generated artifact contract


### Representation

- [VERIFIED/P1] In-memory: list of {path, content} (graph.py candidate state).
- [VERIFIED/P1] Checkpoint: JSON map files: {path: content} (app/checkpoints.py:87-139).
- [VERIFIED/P1] Export: UTF-8 text files in ZIP (app/zip_export.py:10-19).
- [VERIFIED/P1] Preview: files written under state/previews/<run_id>/ (preview_runtime.py:184-192).

### Path/content rules

- [VERIFIED/P1] Allowed roots: frontend/, backend/, tests/, README.md; blocks traversal, absolute paths, .env*, keys and registry files (app/policy.py:22-23,43-44,88-123).
- [VERIFIED/P1] Size caps: batch 25 files/400KB (schemas.py:145,153); candidate 30 files/500KB (schemas.py:137-148).
- [PARTIAL/P1] Cumulative size: total across batches not clearly bounded in reviewed code.
- [VERIFIED/P1] Deletes: unsupported. Patch operation is upsert only (schemas.py:133-136); hunk helper unused.

### Stack support

- [VERIFIED/P1] Declared stack: vue-fastapi-postgres only (schemas.py:7-10).
- [VERIFIED/P1] Dependency allowlist includes Vue/Vite/vue-tsc/vue-router and FastAPI/Pydantic/SQLAlchemy/psycopg (policy.py:30-52).
- [VERIFIED/P1] Verification checks Vue/FastAPI markers, health/CORS/schema, preview/a11y/privacy (verification.py:152-347).

### Migrations and databases

- [PARTIAL/P1] Generated projects expected to include migration/README/seed artifacts by prompt checks (verification.py:17-26).
- [VERIFIED/P0] No real generated-app DB provisioning by orchestrator. Static verifier reports database_persistence=not_run, migration_status=not_run (build_provider.py:50-63). Local preview defaults to per-run SQLite unless PREVIEW_DATABASE_URL is set (settings.py:138-141).

### Binary assets

- [MISSING/P2] ZIP and preview write UTF-8 text only. No binary asset contract found.

### Sanitized actual contract example

```json
{
  "run_request": {
    "project_id": "proj-1",
    "base_revision": "rev-0",
    "prompt": "Build a Vue and FastAPI task tracker",
    "compliance_region": "auto"
  },
  "candidate_file": {
    "path": "backend/app/main.py",
    "content": "from fastapi import FastAPI\napp = FastAPI()\n"
  },
  "build_request": {
    "project_id": "proj-1",
    "run_id": "<uuid>",
    "revision_id": "rev-0",
    "source_hash": "<sha256>",
    "files": [{"path": "backend/app/main.py", "content": "..."}],
    "acceptance_checks": ["health endpoint", "schema"],
    "compliance_profile": {"region": "global"},
    "test_profile": "static"
  },
  "build_result": {
    "build_id": "static-<id>",
    "provider": "static",
    "passed": false,
    "profile": "static_only",
    "runtime_build": "not_run",
    "database_persistence": "not_run",
    "migration_status": "not_run",
    "health_status": "not_run",
    "preview_url": null,
    "checks": [{"name": "python_syntax", "passed": true}],
    "diagnostics": [],
    "warning": "Static analysis only"
  }
}
```


## 10. Build and sandbox compatibility


| Provider | Status | Details |
| --- | --- | --- |
| Static | VERIFIED/PARTIAL | Implemented default. Regex/AST only. Explicit warning that generated code is not run (verification.py:436-439). |
| HTTP | PARTIAL/P0 | Client implemented (build_provider.py:69-133). Provisional contract. No Site-Studio Build Service implementation. |
| Daytona | MISSING/P0 | Stub always raises (build_provider.py:136-156). |
| Docker | MISSING/P2 | No provider found in AI_Web. |
| Local preview | VERIFIED/P0 | Writes files and starts generated FastAPI as subprocess (preview_runtime.py:184-306). Dev-only warning. |


### File transfer

- [VERIFIED/P1] Local preview: direct filesystem write.
- [VERIFIED/P1] HTTP provider: files in JSON body.
- [MISSING/P1] Daytona: no transfer.

### Dependency install / build commands

- [MISSING/P1] No npm install, npm run build, pip install, or build command selection in orchestrator. Preview only launches generated backend with uvicorn.

### Diagnostics

- [VERIFIED/P1] Static checks become verification.checks and failed-check diagnostics (graph.py:872-963; build_provider.py:41-62).
- [VERIFIED/P1] Preview startup failure returns log tail/hints (preview_runtime.py:317-338).

### Preview URL and sandbox IDs

- [VERIFIED/P1] Local preview URL is loopback plus same-origin proxy paths (preview_runtime.py:146-158,341-424).
- [VERIFIED/P1] No external sandbox ID returned by agent providers.
- [PARTIAL/P1] Schema has build.builds.sandbox_id (0008:117-125) but no service writes it.

### Site-Studio comparison

- [VERIFIED/P0] No Build Service code exists.
- [VERIFIED/P1] DB has build.builds, build.build_diagnostics, build.builds.source_snapshot_id, sandbox_id.
- [VERIFIED/P1] Migration 0008 adds generated-app DB metadata and provisioner role, but no provisioning service.
- [PARTIAL/P1] link_build() only links a snapshot to a build (b03_service.py:217-225); it does not build.
- [VERIFIED/P0] Static check success is not runtime proof. No runtime build evidence exists from this audit.

## 11. Database integration assessment (audit-time classification)


### Migration chain


| Migration | Verified effect | Integration relevance |
| --- | --- | --- |
| 0001_baseline.sql | Schemas and 15 baseline tables (31-52,63-390,397-566,573-804,807-988) | Core workspace/build/orchestration/privacy model |
| 0002_integrity.sql | NOT NULL, triggers, composite FKs, indexes (6-341) | Integrity for ownership/runs/builds |
| 0003_rbac_rls.sql | Runtime/worker/readonly roles, identity helpers, grants, RLS (26-457) | Required security boundary |
| 0004_privacy.sql | Privacy lifecycle, audit, runtime-only functions (5-417) | Generated-project erasure/privacy |
| 0005_security_final.sql | Auth role, auth_lookup, worker job binding (4-160) | Service auth/worker identity |
| 0006_backend_integration.sql | Messages, plans, snapshots, build provenance (5-106) | Direct agent persistence target |
| 0007_backend_integrity.sql | Missing PKs, manifest validator, append-only provenance (5-132) | Snapshot/plan integrity |
| 0008_application_databases.sql | App DB metadata, provisioner role, lifecycle, sandbox ID (5-125) | Generated-app DB and sandbox linkage |


### Effective integration tables

- workspace.projects, workspace.project_files, workspace.file_revisions, workspace.project_snapshots, workspace.application_databases.
- orchestration.agent_runs, orchestration.run_events, orchestration.project_messages, orchestration.project_plans.
- build.builds, build.build_diagnostics, build.schema_migrations.
- RLS and grants use app.current_user_id(), app.is_member(), app.workspace_of_project(); no platform-admin bypass over project content (0003:61-141,189-363; 0006:62-106).

### Classification

- [VERIFIED/P1] Implemented DB features: migrations, tables, constraints, roles, grants, RLS, identity helpers, auth boundary, worker job binding, app DB metadata, sandbox ID.
- [VERIFIED/P1] Implemented APIs at audit time: /health, /ready and /projects. I02 subsequently adds the two read-only file routes described above.
- [PARTIAL/P1] Implemented library functions: save sources, append messages, approve plan, snapshot/restore, build link in b03_service.py:44-314; not exposed over HTTP.
- [VERIFIED/P1] Test-only PoC: B02 generated-app fixture and B03 deterministic adapter.
- [MISSING/P0] Planned: agent/build/preview APIs, app DB provisioning service, sandbox lifecycle, production endpoints, frontend wiring.
- [VERIFIED/P1] Migration sufficiency: schema covers most agent persistence needs. Missing pieces are service APIs and mapping, not primarily tables. LangGraph checkpoint/idempotency storage has no explicit Postgres target in current migrations.

## 12. Frontend integration requirements

- [VERIFIED/P1] Active UI is local prototype. WebxApp.tsx uses local state for projects, files, chat, terminal, build and preview.
- [VERIFIED/P1] AI chat explicitly not connected (WebxApp.tsx:229-235,606-627).
- [VERIFIED/P1] Preview is mock with “Local preview/Live runtime not connected” messaging (WebxApp.tsx:638-760).
- [VERIFIED/P1] Monaco is real via @monaco-editor/react dynamic import (WebxApp.tsx:41-47,555-575).
- [VERIFIED/P1] API client is legacy/disconnected. client.ts:9-16 returns disconnected status when base URL unset.
- [VERIFIED/P1] Missing frontend contracts: streamed run events, plan read/edit, file read/save, revisions, snapshots, builds, diagnostics, preview URL/status, export, auth/session.
- [VERIFIED/P1] Workspace CORS blocks typical browser integration. GET-only and Authorization header only (main.py:37-42).
- [VERIFIED/P1] Agent service has no CORS middleware. Browser must go through same-origin BFF/gateway.

### Minimum frontend work later [PROPOSED/P1]

1. Add base URL and auth/session seam to active WebX flow.
2. Add typed client for run create, SSE events, plan approval, file tree/content, build status and preview status.
3. Bind Monaco file content to Workspace-backed revisions.
4. Keep simulated WebX data only when backend disconnected; never present it as real.

## 13. Security and operational risks (at audit time)


| Finding | Status/severity | Case and fix |
| --- | --- | --- |
| Internal service token not implemented in Workspace | VERIFIED/P0 | Agent sends X-Internal-Service-Key; Workspace ignores such a header. Add scoped internal auth carrying verified user/workspace identity. |
| Caller-supplied project_id without user identity | VERIFIED/P0 | Any API-key holder can name another project. Gateway must attach verified user_id; Workspace must enforce RLS membership. |
| Build Service absent | VERIFIED/P0 | BUILD_PROVIDER=http fails at first real build. Implement Build Service or keep static-only and mark runtime unverified. |
| Daytona stub | VERIFIED/P0 | Selecting Daytona always errors. Wire reviewed Daytona module or do not expose option. |
| Local preview executes generated code | VERIFIED/P0 | Generated backend runs on host. Disable in cloud; only sandboxed execution. |
| No distributed task queue/state | VERIFIED/P1 | Multi-replica Container Apps lose in-process tasks. Use queue or single-instance with shared state. |
| SQLite/checkpoint local disk | VERIFIED/P1 | Ephemeral container loses runs. Mount volume or move checkpoint/idempotency state to Postgres. |
| No CORS on Agent; narrow CORS on Workspace | VERIFIED/P1 | Browser calls fail or need permissive changes. Use BFF/same-origin gateway. |
| Unbounded human revise loops | VERIFIED/P2 | Plan/candidate gates can loop forever. Add caps or audit trail limits. |
| Static build reported as verification | VERIFIED/P1 | runtime_build=not_run; do not present as working website. Preserve explicit flags. |
| Binary assets unsupported | VERIFIED/P2 | Any binary file cannot round-trip. Add typed asset storage or reject clearly. |
| Deletes unsupported | PARTIAL/P2 | Generated projects cannot remove files during repair. Add explicit delete operation if required. |
| No lockfile/Docker artifacts | VERIFIED/P1 | Deployments not reproducible. Add lockfile and container image later. |
| /v1/meta exposes full prompts | VERIFIED/P2 | Not secrets, but IP/config exposure. Keep internal-only. |
| Live preview proxy forwards raw paths | PARTIAL/P1 | Guards exist (preview_runtime.py:78-92,452-468), but local runner is not isolation. Do not expose in production. |


## 14. Existing test coverage


### Site-Studio Workspace tests

- [VERIFIED — earlier in this session] python -m pytest -q after B04.1 test isolation fix returned 46 passed, 11 skipped, zero failures. This reconnaissance did not rerun it.
- [VERIFIED/P1] Default-safe coverage from source:
- tests/test_health.py:14-135: health, OpenAPI, CORS, safe errors, readiness distinction, DSN validation, redaction, unreachable DB, admin flag.
- tests/test_projects.py:36-83: Basic auth, verified identity, failure limiter.
- tests/test_b03_service_unit.py:15-81: path safety, manifest/hash validation, role safety, MIME types.
- tests/test_source_fixture_filters.py:14-44: fixture filtering.
- tests/conftest.py:6-10: test config isolated from developer .env; currently untracked.
- [UNVERIFIED/P1] Gated tests not run: test_projects_db.py (RUN_DB_INTEGRATION=1), test_b03_database.py (RUN_B03_PROOF=1), test_b02_source_restore.py (RUN_B02_PROOF=1). They require disposable Docker/PG16; B02 also needs npm/build deps.

### AI_Web agent tests

- [VERIFIED/P1] Present: AI_Web/tests/test_orchestration.py uses fake model and temp SQLite/checkpoint dirs.
- [PARTIAL/P1] Covers: policy/prompt/compliance fixtures, strict contracts, API flow with fake model, static/preview behavior as coded.
- [UNVERIFIED/P1] No reliable pass result found in this audit. Not run.
- [MISSING/P1] No integration tests for real Ollama, Gemini, Workspace, Build Service, LangSmith, Daytona, sandbox lifecycle or generated app runtime.

### Safe later tests [PROPOSED/P1]

- Site-Studio default pytest suite.
- AI_Web fake-model unit suite.
- Contract tests using in-memory fakes for Workspace/Build clients.
- Gated PG16 tests in disposable environment only.
- No live model API calls. No real generated-app execution outside sandbox.

## 15. Missing or incompatible components (at audit time)

 1. [VERIFIED/P0] Workspace read/write endpoints for manifest, files batch, candidates, revision commit.
 2. [VERIFIED/P0] Internal service authentication with user/workspace identity propagation.
 3. [VERIFIED/P0] Build Service implementing POST /builds and GET /health.
 4. [VERIFIED/P0] Daytona provider implementation or removal from exposed options.
 5. [VERIFIED/P0] Cloud-safe preview execution. Current local runner is dev-only.
 6. [VERIFIED/P1] Model gateway for remote OpenAI-compatible Qwen.
 7. [VERIFIED/P1] Frontend API contracts/client wiring for generation, SSE, plans, files, builds and preview.
 8. [VERIFIED/P1] Container/deployment artifacts and lockfile.
 9. [VERIFIED/P1] Distributed run state or single-replica operational constraint.
10. [VERIFIED/P1] Restore-after-sandbox-removal flow from Postgres revisions/snapshots.
11. [VERIFIED/P2] Delete/binary artifact support.
12. [VERIFIED/P2] Docs artifacts referenced by AI_Web README are absent.

## 16. Recommended integration sequence

- [PROPOSED/P1] Smallest viable order:
1. Freeze internal contracts first.
- Workspace: manifest, files batch, candidate, commit, run/events, messages, plans.
- Build: POST /builds, GET /health, BuildResult.
- Define internal auth and identity propagation.
2. Implement Workspace contract seams.
- Keep Postgres authoritative.
- Enforce RLS and verified user identity.
- Do not let Agent write directly to tables without Workspace-owned API.
3. Switch Agent remote persistence adapter to those contracts.
- Add request/response mapping in adapters/persistence.py.
- Keep JSON batch checkpoints only for resume state.
4. Add model gateway for hosted Qwen.
- Preserve HybridLLMRouter, graph, prompts and schemas.
- Keep Ollama as dev fallback.
5. Implement or attach Build Service.
- Use Daytona/sandbox lifecycle behind Build Service.
- Return BuildResult, diagnostics, preview URL and sandbox ID.
6. Add frontend BFF/gateway.
- User auth, CORS, SSE proxy, typed contracts.
- Bind active WebX UI to real run/file/build/preview state.
7. Containerize and harden.
- Disable local preview in production.
- Add lockfile, health/readiness, secret refs, shared state or single-replica constraint.

## 17. Files requiring changes later


### AI_Web

- app/adapters/persistence.py — map to real Workspace endpoints and auth.
- app/adapters/models.py — align DTOs with frozen contract.
- app/adapters/build_provider.py — attach real Build Service/Daytona provider.
- app/model.py or new sibling client — remote OpenAI-compatible structured client.
- app/llm_router.py — gateway selection and fallback config.
- app/settings.py — remote URLs, tokens, checkpoint mode, production safety.
- app/main.py — readiness, auth identity propagation, disable local preview in prod.
- app/preview_runtime.py — gate/disable local execution; replace with sandbox preview URL.
- tests/test_orchestration.py — add fake contract tests.

### Site-Studio

- backend/workspace-service/app/main.py — new endpoints, internal auth dependency, request/response handlers.
- backend/workspace-service/app/ — new contract models and service functions.
- backend/workspace-service/app/b03_service.py — expose library functions behind routes.
- backend/workspace-service/app/database.py — any internal identity/session helpers needed.
- backend/workspace-service/tests/ — contract tests.
- frontend/src/lib/api/contracts.ts — new frontend contracts.
- frontend/src/lib/api/client.ts — new client methods.
- frontend/src/components/webx/WebxApp.tsx — bind active UI to real state.
- New BFF/gateway and Build Service locations — currently absent.
No migrations need immediate change for core persistence mapping. Add migration only if checkpoint/idempotency storage becomes a first-class Postgres requirement.

## 18. Final integration readiness verdict (at audit time)

- [VERIFIED/P1] Not ready for production integration. Core orchestration is real. Missing internal contracts, Build Service, cloud-safe execution and frontend wiring block deployment.
- [VERIFIED/P1] Ready for adapter-level integration phase. Preserve LangGraph graph, prompts, schemas and Site-Studio migrations/RLS. Add small seams around them.
- [PROPOSED/P1] Biggest risk: letting Agent become a second source of truth for projects. Keep Postgres authoritative. Keep SQLite only for graph/checkpoint mechanics if needed.

## Final decision requirements (audit-time answers, reconciled with I02)

1. Can the AI_Web service be integrated without a rewrite? Yes. Integrate at adapter/provider boundary. Keep graph, prompts, state and agents unchanged. Add Workspace/Build/model contract adapters.
2. Can Qwen be moved to a remote API without rewriting LangGraph? Yes. Graph calls provider methods, not Ollama classes directly. Add one structured-output client behind HybridLLMRouter; map Ollama format to remote response_format. No graph rewrite.
3. Are PostgreSQL migrations sufficient for his persistence requirements? Mostly yes for domain state. project_files, revisions, messages, plans, snapshots, runs, events, builds, diagnostics, app DB metadata and sandbox ID exist. Missing: service APIs, explicit checkpoint/idempotency mapping and provisioning implementation. No immediate schema rewrite required.
4. Can his existing build provider work with our execution architecture? Static: no runtime proof. HTTP: only after Build Service exists. Daytona: no, stub. Local preview: no, cloud-unsafe. Best fit is BUILD_PROVIDER=http pointing to a new Build Service that owns Daytona/sandbox lifecycle.
5. Which exact API contract mismatches must be fixed?
- GET /projects/{id}/files and POST /projects/{id}/files/batch were missing at audit time and are now implemented by I02 as read-only routes.
- POST /projects/{id}/candidates missing.
- PATCH /projects/{id}/files missing.
- POST /builds missing.
- GET {BUILD}/health missing.
- I02 verifies X-Internal-Service-Key and delegated user/workspace claims on its read-only routes; no token issuer or write authorization flow exists yet.
- Gateway integration and end-user identity propagation to the AI_Web service remain future work.
- Frontend ProjectSummary[] shape does not match Workspace /projects.
- Workspace CORS allows only GET and Authorization.
6. What is the minimum viable integration path? Freeze internal contracts. I02 now implements the read-only manifest and batch-file routes with internal auth. Candidate/commit endpoints remain future work. Switch the AI_Web remote persistence adapter after aligning its read contract. Add hosted-Qwen model gateway. Implement HTTP Build Service wrapper. Add BFF for frontend. Keep graph and migrations unchanged.
7. What should we preserve unchanged? Migrations 0001–0008, RLS/RBAC/auth boundaries, runtime identity handling, six-agent LangGraph graph, prompts, strict generation schemas, human gates, repair limit, health/readiness separation, WebX visual baseline.
8. What was the first implementation task after this audit? Implement the authoritative Agent↔Workspace read contract: request/response models, internal service auth with verified user/workspace identity, then GET /projects/{id}/files and POST /projects/{id}/files/batch. I02 completes this read-only scope without touching graph, prompts or migrations.

---

## Editorial integration notes

The source audit did not include the requested Mermaid diagram. The following is a conceptual reconstruction of the reported nodes and human gates, not a verified exact edge listing. Inspect graph.py for exact transition predicates before implementation.

```mermaid
flowchart TD
  S[Supervisor] --> A[Architect]
  A --> P{Human plan approval}
  P -->|Revise| A
  P -->|Approve| G[Code generation]
  G --> T[Testing]
  T -->|Pass| Q[Code quality]
  T -->|Fail| D[Debugger]
  Q -->|Blocking findings| D
  D -->|Repair and retry| T
  D -->|Budget exhausted| F[Failed run]
  Q -->|Acceptable| R{Human candidate review}
  R -->|Revise| G
  R -->|Approve| C[Approved candidate]
```

**Immediate next step after this checkpoint:** Align the AI_Web adapter with the I02 read-only manifest and batch-file contract. The read-only Workspace endpoints are complete; candidate/commit, real build, hosted model, frontend and deployment remain separate subsequent checkpoints. Keep the graph, prompts and existing migrations unchanged.
