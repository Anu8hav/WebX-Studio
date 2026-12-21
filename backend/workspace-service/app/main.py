import logging
import threading
import time
from collections import defaultdict, deque
from uuid import UUID

import bcrypt
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import ValidationError

from app.b03_service import (
    PayloadTooLargeError,
    SnapshotIntegrityError,
    read_snapshot_files,
    read_snapshot_manifest,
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
from app.service_auth import DelegationIdentity, verify_delegation, verify_internal_service_key
from app.auth_service import (
    current_user as auth_current_user,
    login as auth_login,
    logout as auth_service_logout,
    me as auth_me,
    register as auth_register,
)
from app.b06_service import (
    bootstrap_workspace,
    create_project as b06_create_project,
    get_project as b06_get_project,
    reopen_project as b06_reopen_project,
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

app = FastAPI(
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
    allow_headers=["Authorization", "Content-Type"],
)

basic_auth = HTTPBasic(auto_error=False)
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempt_lock = threading.Lock()

PROJECT_COLUMNS = (
    "id",
    "workspace_id",
    "created_by",
    "name",
    "description",
    "framework",
    "status",
    "created_at",
    "updated_at",
)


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


def load_projects(user_id: str, dsn: str | None = None) -> list[dict]:
    with runtime_session(user_id, dsn) as conn:
        rows = conn.execute(
            "SELECT id, workspace_id, created_by, name, description, framework, "
            "status, created_at, updated_at FROM workspace.projects "
            "ORDER BY updated_at DESC, id"
        ).fetchall()
    return [dict(zip(PROJECT_COLUMNS, row)) for row in rows]


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, __: RequestValidationError) -> JSONResponse:
    logger.warning("request validation failed")
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, __: Exception) -> JSONResponse:
    logger.exception("unhandled error")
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
    identity: DelegationIdentity = Depends(verify_delegation),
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
        )
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None


@app.post("/projects/{project_id}/files/batch", response_model=dict)
async def get_project_files_batch(
    project_id: str,
    request: Request,
    identity: DelegationIdentity = Depends(verify_delegation),
    _: None = Depends(verify_internal_service_key),
) -> JSONResponse:
    project_id = _canonical_id(project_id)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BATCH_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail="Request too large")
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        payload = BatchFilesRequest.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(status_code=422, detail="Invalid request") from None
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
        )
    except (LookupError, PayloadTooLargeError, SnapshotIntegrityError, DatabaseUnavailable, ValueError) as exc:
        raise _read_failure(exc) from None
    response = JSONResponse(content={"files": files})
    if len(response.body) > MAX_BATCH_RESPONSE_BYTES:
        raise HTTPException(status_code=413, detail="Response too large")
    return response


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


@app.post("/projects", response_model=ProjectResponse)
def create_project_route(
    body: CreateProjectRequest, user_id: str = Depends(get_current_user)
) -> ProjectResponse:
    try:
        return b06_create_project(
            user_id, body.workspace_id, body.name, body.description,
            body.framework, _runtime_dsn(),
        )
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


# ---------------------------------------------------------------------------
# I03 agent source persistence
# ---------------------------------------------------------------------------


@app.post("/projects/{project_id}/candidates")
def create_candidate_route(
    project_id: str, body: CandidateSnapshotPayload, user_id: str = Depends(get_current_user)
) -> dict:
    if str(body.project_id) != project_id:
        raise HTTPException(status_code=409, detail="Source conflict")
    try:
        return i03_create_candidate(user_id, project_id, body.model_dump(), _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None


@app.patch("/projects/{project_id}/files", response_model=CommitRevisionResult)
def commit_revision_route(
    project_id: str, body: CommitRevisionRequest, user_id: str = Depends(get_current_user)
) -> CommitRevisionResult:
    if str(body.project_id) != project_id:
        raise HTTPException(status_code=409, detail="Source conflict")
    try:
        return i03_commit_revision(user_id, project_id, body.model_dump(), _runtime_dsn())
    except psycopg.Error as exc:
        raise _write_failure(exc) from None

