import asyncio
from contextlib import asynccontextmanager
import logging
import threading
import time
from collections import defaultdict, deque
from uuid import UUID

import bcrypt
import httpx
import psycopg
from fastapi import Header, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.b03_service import (
    PayloadTooLargeError,
    SnapshotIntegrityError,
    read_snapshot_files,
    read_snapshot_manifest,
)
from app import integration_service as integration
from app.contracts import (
    AssignmentProof, StopProof, PlanDecision, PreviewStart, CommandAck, RunView, EventPage, PreviewView,
)
from app.config import get_settings
from app.contracts import (
    BatchFilesRequest,
    MAX_BATCH_REQUEST_BYTES,
    MAX_BATCH_RESPONSE_BYTES,
)
from app.database import (
    DatabaseUnavailable,
    auth_session,
    check_database,
    get_database_settings,
    runtime_session,
)
from app.service_auth import (
    DelegationIdentity,
    verify_candidate_write_delegation,
    verify_internal_service_key,
    verify_read_delegation,
    reject_mixed_credentials,
)
from app.delegation_service import (
    issue_initial_delegation,
    renew_delegation,
    reassign_run,
    run_service_state,
)
from app.auth_service import (
    current_user as auth_current_user,
    login as auth_login,
    logout as auth_service_logout,
    me as auth_me,
    register as auth_register,
)
from app.b06_service import (
    bootstrap_workspace,
    list_projects as load_projects,
    get_project as b06_get_project,
    reopen_project as b06_reopen_project,
    archive_project as b06_archive_project,
    update_project as b06_update_project,
)
from app.i03_service import commit_revision as i03_commit_revision
from app.i03_service import create_candidate as i03_create_candidate
from app.contracts import (
    CandidateSnapshotPayload,
    CommitRevisionRequest,
    CommitRevisionResult,
    CreateProjectRequest,
    CreateWorkspaceRequest,
    LoginRequest,
    ProjectResponse,
    RegisterRequest,
    ReopenProjectResponse,
    TokenResponse,
    UpdateProjectRequest,
    UserProfile,
    WorkspaceResponse,
)

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("workspace-service")


@asynccontextmanager
async def lifespan(_):
    async def poll():
        while True:
            try:
                await asyncio.to_thread(integration.dispatch_due, _dispatch_run)
            except Exception:
                logger.warning("Agent dispatcher unavailable")
            await asyncio.sleep(2)

    cfg = get_settings()
    worker = asyncio.create_task(poll()) if cfg.agent_service_url and cfg.runtime_database_dsn else None
    try:
        yield
    finally:
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)


app = FastAPI(
    lifespan=lifespan,
    dependencies=[Depends(reject_mixed_credentials)],
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)

basic_auth = HTTPBasic(auto_error=False)
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempt_lock = threading.Lock()

def clear_attempts(key: str) -> None:
    with _attempt_lock:
        _failed_attempts.pop(key, None)


def record_failure(key: str, settings) -> None:
    now = time.monotonic()
    with _attempt_lock:
        attempts = _failed_attempts[key]
        cutoff = now - settings.auth_failure_window_seconds
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        attempts.append(now)


def failure_limit_reached(key: str, settings) -> bool:
    now = time.monotonic()
    with _attempt_lock:
        attempts = _failed_attempts[key]
        cutoff = now - settings.auth_failure_window_seconds
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return len(attempts) >= settings.auth_failure_limit


def password_matches(password: str, encoded_hash: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), encoded_hash.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def lookup_credentials(email: str, dsn: str) -> tuple[str, str] | None:
    with auth_session(dsn) as conn:
        row = conn.execute(
            "SELECT user_id, password_hash FROM app.auth_lookup(%s)", (email,)
        ).fetchone()
    if row is None:
        return None
    return str(row[0]), row[1]


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, __: RequestValidationError) -> JSONResponse:
    logger.warning("request validation failed")
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})


@app.exception_handler(DatabaseUnavailable)
async def unavailable_handler(_: Request, __: DatabaseUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, __: Exception) -> JSONResponse:
    logger.error("unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "workspace-service"}


@app.get("/ready")
def readiness() -> dict[str, str]:
    try:
        check_database()
    except DatabaseUnavailable as exc:
        logger.warning("database readiness failed: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    return {"status": "ok", "database": "ok"}


@app.get("/projects")
def list_projects(
    request: Request,
    credentials: HTTPBasicCredentials | None = Depends(basic_auth),
) -> list[dict]:
    settings = get_settings()
    try:
        runtime_dsn, auth_dsn = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))

    if request.headers.get("authorization", "").startswith("Bearer "):
        return load_projects(get_current_user(request), runtime_dsn)
    denied = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
        headers={"WWW-Authenticate": "Basic"},
    )
    client_key = request.client.host if request.client else "unknown"
    if credentials is None or failure_limit_reached(client_key, settings):
        logger.warning("authentication rejected")
        raise denied

    try:
        account = lookup_credentials(credentials.username, auth_dsn)
    except DatabaseUnavailable as exc:
        logger.warning("authentication database error: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    if account is None or not password_matches(credentials.password, account[1]):
        record_failure(client_key, settings)
        logger.warning("authentication failed")
        raise denied

    clear_attempts(client_key)
    try:
        return load_projects(account[0], runtime_dsn)
    except DatabaseUnavailable as exc:
        logger.warning("workspace database error: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))


def _canonical_id(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Invalid request") from None


def _source_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Source snapshot not available")


def _runtime_dsn() -> str:
    try:
        runtime_dsn, _ = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from None
    return runtime_dsn


def _read_failure(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return _source_not_found()
    if isinstance(exc, PayloadTooLargeError):
        return HTTPException(status_code=413, detail="Request too large")
    if isinstance(exc, SnapshotIntegrityError):
        logger.warning("snapshot integrity check failed")
        return HTTPException(status_code=500, detail="Snapshot integrity mismatch")
    if isinstance(exc, DatabaseUnavailable):
        logger.warning("workspace database error: %s", exc)
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail="Invalid request")
    raise exc


def _write_failure(exc: Exception) -> HTTPException:
    """Map database write failures to safe client responses.

    Authorization denials and conflicts are reported with their proper status;
    everything else is a generic 500 so no schema or query detail leaks.
    """
    if isinstance(exc, psycopg.errors.InsufficientPrivilege):
        return HTTPException(status_code=403, detail="Forbidden")
    if isinstance(exc, psycopg.errors.UniqueViolation):
        return HTTPException(status_code=409, detail="Conflict")
    return HTTPException(status_code=500, detail="Internal server error")


def _bearer_token(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return auth[len("Bearer "):]


def get_current_user(request: Request) -> str:
    reject_mixed_credentials(request)
    """Server-verified user identity from a session token.

    Rejects missing, expired, tampered, blocklisted (logged out) and inactive
    sessions. Never accepts client-supplied identity.
    """
    settings = get_settings()
    try:
        runtime_dsn, _ = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    return auth_current_user(_bearer_token(request), runtime_dsn, settings)


@app.get("/projects/{project_id}/files")
def get_project_files(
    project_id: str,
    revision_id: str = Query(...),
    metadata_only: str | None = Query(default=None),
    active_file: str | None = Query(default=None),
    identity: DelegationIdentity = Depends(verify_read_delegation),
    _: None = Depends(verify_internal_service_key),
) -> dict:
    if metadata_only != "true":
        raise HTTPException(status_code=422, detail="Invalid request")
    project_id = _canonical_id(project_id)
    revision_id = _canonical_id(revision_id)
    if identity.project_id != project_id or identity.base_revision != revision_id:
        raise _source_not_found()
    try:
        return read_snapshot_manifest(
            identity.user_id,
            project_id,
            revision_id,
            identity.workspace_id,
            identity.run_id,
            identity.base_revision,
            active_file,
            _runtime_dsn(),
            delegation=identity,
        )
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None


@app.post("/projects/{project_id}/files/batch", response_model=dict)
async def get_project_files_batch(
    project_id: str,
    request: Request,
    identity: DelegationIdentity = Depends(verify_read_delegation),
    _: None = Depends(verify_internal_service_key),
) -> JSONResponse:
    project_id = _canonical_id(project_id)
    payload = await _batch_body(request)
    revision_id = str(payload.revision_id)
    if identity.project_id != project_id or identity.base_revision != revision_id:
        raise _source_not_found()
    try:
        files = read_snapshot_files(
            identity.user_id,
            project_id,
            revision_id,
            payload.paths,
            identity.workspace_id,
            identity.run_id,
            identity.base_revision,
            _runtime_dsn(),
            delegation=identity,
        )
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None
    return _batch_response(files)


def _batch_response(files):
    response = JSONResponse(content={"files": files})
    if len(response.body) > MAX_BATCH_RESPONSE_BYTES:
        raise HTTPException(status_code=413, detail="Response too large")
    return response


async def _batch_body(request: Request) -> BatchFilesRequest:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BATCH_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail="Request too large")
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        return BatchFilesRequest.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(status_code=422, detail="Invalid request") from None


@app.get("/workspaces", response_model=list[WorkspaceResponse])
def list_workspaces(user_id: str = Depends(get_current_user)):
    with runtime_session(user_id, _runtime_dsn()) as conn:
        rows = conn.execute("SELECT id::text,name,description,owner_id::text,created_at,updated_at "
                            "FROM workspace.workspaces WHERE app.is_member(id) ORDER BY updated_at DESC,id").fetchall()
    return [dict(zip(WorkspaceResponse.model_fields, row)) for row in rows]


@app.get("/projects/{project_id}/source")
def user_source(project_id: UUID, revision_id: UUID | None = None, active_file: str | None = None,
                user_id: str = Depends(get_current_user)):
    project = b06_get_project(user_id, str(project_id), _runtime_dsn())
    revision = str(revision_id) if revision_id else project["snapshot_id"]
    if not revision:
        raise _source_not_found()
    try:
        return read_snapshot_manifest(user_id, str(project_id), revision, project["workspace_id"],
                                      None, revision, active_file, _runtime_dsn())
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None


@app.post("/projects/{project_id}/source/batch")
def user_batch(project_id: UUID, user_id: str = Depends(get_current_user),
               payload: BatchFilesRequest = Depends(_batch_body)):
    project = b06_get_project(user_id, str(project_id), _runtime_dsn())
    revision = str(payload.revision_id)
    try:
        return _batch_response(read_snapshot_files(user_id, str(project_id), revision, payload.paths,
                               project["workspace_id"], None, revision, _runtime_dsn()))
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None



# ---------------------------------------------------------------------------
# B05 authentication
# ---------------------------------------------------------------------------


@app.post("/auth/register", response_model=UserProfile)
def register(body: RegisterRequest, request: Request) -> UserProfile:
    settings = get_settings()
    try:
        runtime_dsn, auth_dsn = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    client_key = request.client.host if request.client else "unknown"
    try:
        return auth_register(
            body.email, body.password, body.full_name,
            runtime_dsn, auth_dsn, settings, client_key,
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("registration failed")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request) -> TokenResponse:
    settings = get_settings()
    try:
        runtime_dsn, auth_dsn = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    client_key = request.client.host if request.client else "unknown"
    return auth_login(
        body.email, body.password, runtime_dsn, auth_dsn, settings, client_key
    )


@app.get("/auth/me", response_model=UserProfile)
def me(user_id: str = Depends(get_current_user)) -> UserProfile:
    settings = get_settings()
    try:
        runtime_dsn, _ = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    return auth_me(user_id, runtime_dsn)


@app.post("/auth/logout")
def logout(request: Request) -> dict[str, bool]:
    settings = get_settings()
    try:
        runtime_dsn, _ = get_database_settings()
    except DatabaseUnavailable as exc:
        logger.warning("database configuration rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    auth_service_logout(_bearer_token(request), runtime_dsn, settings)
    return {"ok": True}


# ---------------------------------------------------------------------------
# B06 workspace and project lifecycle
# ---------------------------------------------------------------------------


@app.post("/workspaces", response_model=WorkspaceResponse)
def create_workspace(
    body: CreateWorkspaceRequest, user_id: str = Depends(get_current_user)
) -> WorkspaceResponse:
    try:
        return bootstrap_workspace(user_id, body.name, body.description, _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


class CreateRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=10, max_length=12000)


class DelegationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID
    scope: str = "project.files.read project.candidates.write"
    run_authorization_grant: str = Field(default="", max_length=500, repr=False)
    refresh_token: str = Field(default="", max_length=500, repr=False)


class RunStateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_authorization_grant: str = Field(min_length=20, max_length=500, repr=False)
    status: str | None = None
    candidate_id: UUID | None = None
    source_hash: str | None = None


def _dispatch_run(ctx, secret, prompt):
    cfg = get_settings()
    if not cfg.agent_service_url or not cfg.internal_service_key:
        raise HTTPException(503, "Agent dispatch unavailable")
    try:
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            result = client.post(cfg.agent_service_url.rstrip("/") + "/internal/runs",
                headers={"X-Internal-Service-Key": cfg.internal_service_key},
                json={"run_id": ctx["run_id"], "project_id": ctx["project_id"],
                      "base_revision": ctx["base_revision"], "prompt": prompt,
                      "run_authorization_grant": secret})
            if result.status_code in {401,403,409,422}:
                raise HTTPException(result.status_code, "Agent rejected dispatch")
            result.raise_for_status()
            if result.status_code != 202 or result.json().get("run_id") != ctx["run_id"]:
                raise ValueError
    except (ValueError, AttributeError, httpx.HTTPError):
        raise HTTPException(503, "Agent dispatch failed; resume the authorized run") from None


def _notify_agent_approval(run_id):
    cfg = get_settings()
    if not cfg.agent_service_url or not cfg.internal_service_key:
        return
    try:
        with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
            response = client.post(cfg.agent_service_url.rstrip("/") + f"/internal/runs/{run_id}/approval",
                                   headers={"X-Internal-Service-Key": cfg.internal_service_key})
            response.raise_for_status()
    except httpx.HTTPError:
        # The user commit is durable. A verified redispatch recovers this notification.
        logger.warning("Agent approval notification deferred")


def request_key(idempotency_key: str = Header(min_length=8, max_length=128)):
    if not idempotency_key.strip():
        raise HTTPException(422, "Invalid request")
    return idempotency_key


@app.post("/projects/{project_id}/runs", status_code=202)
def create_authorized_run(project_id: UUID, body: CreateRunRequest, user_id: str = Depends(get_current_user),
                          key: str = Depends(request_key)):
    cfg = get_settings()
    if not cfg.agent_service_url or not cfg.internal_service_key:
        raise HTTPException(503, "Agent dispatch unavailable")
    return integration.run_create(user_id, str(project_id), key, body.prompt, _dispatch_run)


@app.post("/projects/{project_id}/runs/{run_id}/resume", status_code=202)
def resume_authorized_run(project_id: str, run_id: str, user_id: str = Depends(get_current_user)):
    ctx, secret, prompt = reassign_run(user_id, project_id, run_id, _runtime_dsn())
    if not integration.send_run(ctx, secret, prompt, _dispatch_run):
        raise HTTPException(503, "Dispatch failed")
    return {"run_id": ctx["run_id"], "dispatched": True}


@app.post("/internal/delegations/issue")
def issue_delegation_route(body: DelegationRequest, service: str = Depends(verify_internal_service_key)):
    if body.refresh_token:
        raise HTTPException(401, "Unauthorized")
    return issue_initial_delegation(run_id=str(body.run_id), service=service, scope=body.scope,
        run_authorization_grant=body.run_authorization_grant, settings=get_settings(), dsn=_runtime_dsn())


RUN = "/projects/{project_id}/runs/{run_id}"


@app.get(RUN, response_model=RunView, response_model_exclude_unset=True)
def user_run_state(project_id: UUID, run_id: UUID, user_id: str = Depends(get_current_user)):
    return integration.run_view(user_id, str(project_id), str(run_id))


def authorized_run(project_id: UUID, run_id: UUID, user_id: str = Depends(get_current_user)):
    with runtime_session(user_id) as conn:
        return integration.load_run(conn, user_id, str(project_id), str(run_id))


@app.get(RUN + "/events", response_model=EventPage)
def run_events(after: int = Query(0, ge=0, le=2**63-1), limit: int = Query(100, ge=1, le=100),
               run=Depends(authorized_run)):
    data = integration.observation(run, after, limit)
    return {"events": data["events"], "next_after": data["next_after"]}


@app.post(RUN + "/plan-approval", status_code=202, response_model=CommandAck)
def decide_plan(project_id: UUID, run_id: UUID, body: PlanDecision,
                user: str = Depends(get_current_user), key: str = Depends(request_key)):
    return integration.enqueue(user,str(project_id),str(run_id),key,"plan_approval",body.model_dump(mode="json"))


@app.post(RUN + "/preview/start", status_code=202, response_model=CommandAck)
def start_preview(project_id: UUID, run_id: UUID, body: PreviewStart,
                  user: str = Depends(get_current_user), key: str = Depends(request_key)):
    return integration.enqueue(user,str(project_id),str(run_id),key,"preview_start",body.model_dump(mode="json"))


async def empty_body(request: Request):
    async for chunk in request.stream():
        if chunk:
            raise HTTPException(422, "Invalid request")


@app.post(RUN + "/preview/stop", status_code=202, response_model=CommandAck, dependencies=[Depends(empty_body)])
def stop_preview(project_id: UUID, run_id: UUID, user: str = Depends(get_current_user),
                 key: str = Depends(request_key)):
    return integration.enqueue(user,str(project_id),str(run_id),key,"preview_stop",{})


@app.post(RUN + "/cancel", status_code=202, response_model=CommandAck, dependencies=[Depends(empty_body)])
def cancel_authorized_run(project_id: UUID, run_id: UUID, user: str = Depends(get_current_user),
                          key: str = Depends(request_key)):
    return integration.enqueue(user,str(project_id),str(run_id),key,"cancel",{})


@app.get(RUN + "/preview/status", response_model=PreviewView)
def preview_status(run=Depends(authorized_run)):
    return integration.preview_read(run, "status")


@app.get(RUN + "/preview/url")
def preview_url(run=Depends(authorized_run)):
    return JSONResponse(integration.preview_read(run, "url"), headers={"Cache-Control":"no-store"})


@app.post("/internal/runs/{run_id}/commands/{command_id}/verify")
def verify_command(run_id: UUID, command_id: UUID, body: AssignmentProof | StopProof,
                   service: str = Depends(verify_internal_service_key)):
    return integration.verify(str(run_id), str(command_id), service, body.model_dump())


@app.get("/projects/{project_id}/candidates/{candidate_id}")
def inspect_candidate(project_id: str, candidate_id: str, user_id: str = Depends(get_current_user)):
    with runtime_session(user_id, _runtime_dsn()) as conn:
        row = conn.execute("SELECT id,run_id,base_revision,source_hash,files,committed,committed_revision_id "
            "FROM workspace.candidate_snapshots WHERE id=%s AND project_id=%s AND created_by=%s",
            (_canonical_id(candidate_id), _canonical_id(project_id), user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Candidate not found")
    return {"candidate_id": str(row[0]), "run_id": str(row[1]), "base_revision": str(row[2]),
            "source_hash": row[3], "files": row[4], "committed": row[5],
            "revision_id": str(row[6]) if row[6] else None}


@app.post("/internal/delegations/renew")
def renew_delegation_route(body: DelegationRequest, service: str = Depends(verify_internal_service_key)):
    if body.run_authorization_grant:
        raise HTTPException(401, "Unauthorized")
    return renew_delegation(run_id=str(body.run_id), service=service, scope=body.scope,
        refresh_token=body.refresh_token, settings=get_settings(), dsn=_runtime_dsn())


@app.post("/internal/runs/{run_id}/state")
def service_run_state(run_id: str, body: RunStateRequest, service: str = Depends(verify_internal_service_key)):
    return run_service_state(_canonical_id(run_id), body.run_authorization_grant, service,
                             body.status, _runtime_dsn(), candidate_id=body.candidate_id, source_hash=body.source_hash)


@app.post("/projects", response_model=ProjectResponse)
def create_project_route(
    body: CreateProjectRequest, user_id: str = Depends(get_current_user), key: str = Depends(request_key)
) -> ProjectResponse:
    try:
        return integration.project_create(user_id, key, body.model_dump())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


@app.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project_route(
    project_id: str, user_id: str = Depends(get_current_user)
) -> ProjectResponse:
    return b06_get_project(user_id, project_id, _runtime_dsn())


@app.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project_route(
    project_id: str, body: UpdateProjectRequest, user_id: str = Depends(get_current_user)
) -> ProjectResponse:
    try:
        return b06_update_project(
            user_id, project_id, body.name, body.description, body.framework, _runtime_dsn()
        )
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


@app.post("/projects/{project_id}/reopen", response_model=ReopenProjectResponse)
def reopen_project_route(
    project_id: str, user_id: str = Depends(get_current_user)
) -> ReopenProjectResponse:
    try:
        return b06_reopen_project(user_id, project_id, _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


@app.post("/projects/{project_id}/archive", response_model=ReopenProjectResponse)
def archive_project_route(project_id: str, user_id: str = Depends(get_current_user)) -> ReopenProjectResponse:
    try:
        return b06_archive_project(user_id, project_id, _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


# ---------------------------------------------------------------------------
# I03 agent source persistence
# ---------------------------------------------------------------------------


def candidate_actor(request: Request) -> str:
    if "x-delegation" in request.headers or "x-internal-service-key" in request.headers:
        cfg = get_settings()
        verify_internal_service_key(request.headers.get("x-internal-service-key"), cfg)
        identity = verify_candidate_write_delegation(request.headers.get("x-delegation", ""), cfg)
        request.state.delegation = identity
        return identity.user_id
    return get_current_user(request)


@app.post("/projects/{project_id}/candidates")
def create_candidate_route(
    project_id: str, body: CandidateSnapshotPayload, request: Request,
    user_id: str = Depends(candidate_actor)
) -> dict:
    identity = getattr(request.state, "delegation", None)
    if identity and (identity.project_id != project_id or identity.run_id != body.run_id
                     or identity.base_revision != body.base_revision):
        raise HTTPException(403, "Forbidden")
    if str(body.project_id) != project_id:
        raise HTTPException(status_code=409, detail="Source conflict")
    try:
        return i03_create_candidate(user_id, project_id, body.model_dump(), _runtime_dsn(), delegation=identity)
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


@app.patch("/projects/{project_id}/files", response_model=CommitRevisionResult)
def commit_revision_route(
    project_id: str, body: CommitRevisionRequest, request: Request,
    user_id: str = Depends(get_current_user)
) -> CommitRevisionResult:
    if "x-delegation" in request.headers or "x-internal-service-key" in request.headers:
        raise HTTPException(403, "User approval required")
    if str(body.project_id) != project_id:
        raise HTTPException(status_code=409, detail="Source conflict")
    try:
        result = i03_commit_revision(user_id, project_id, body.model_dump(), _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None
    _notify_agent_approval(body.run_id)
    return result
