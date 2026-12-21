"""B05 authentication: registration, login, sessions and current user.

Identity is server-verified only: passwords are checked through the dedicated
`app.auth_lookup` boundary and sessions are server-signed JWTs with a
PostgreSQL blocklist for logout invalidation. No client-supplied identity or
admin flag is ever trusted.
"""
from collections import defaultdict, deque
from threading import Lock
import time
from time import monotonic
from uuid import UUID, uuid4

import bcrypt
import jwt
import psycopg
from fastapi import HTTPException, status

from app.config import get_settings
from app.contracts import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfile,
)
from app.database import auth_session, plain_session, runtime_session

SESSION_ISSUER = "site-studio-workspace"
SESSION_AUDIENCE = "site-studio-workspace"

_FAILED_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_ATTEMPT_LOCK = Lock()


def _require_session_secret(settings) -> None:
    if not settings.session_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session signing unavailable",
        )


def _password_matches(password: str, encoded_hash: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), encoded_hash.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def _clear_attempts(key: str) -> None:
    with _ATTEMPT_LOCK:
        _FAILED_ATTEMPTS.pop(key, None)


def _record_failure(key: str, settings) -> None:
    now = monotonic()
    with _ATTEMPT_LOCK:
        attempts = _FAILED_ATTEMPTS[key]
        cutoff = now - settings.auth_failure_window_seconds
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        attempts.append(now)


def _failure_limit_reached(key: str, settings) -> bool:
    now = monotonic()
    with _ATTEMPT_LOCK:
        attempts = _FAILED_ATTEMPTS[key]
        cutoff = now - settings.auth_failure_window_seconds
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return len(attempts) >= settings.auth_failure_limit


_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid credentials",
)


def _canonical_id(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Invalid request") from None


def _auth_error() -> HTTPException:
    return _UNAUTHORIZED


def create_access_token(user_id: str, settings) -> tuple[str, str, int]:
    """Issue a server-signed session JWT. Workspace is the sole signing authority."""
    _require_session_secret(settings)
    ttl = int(settings.session_ttl_seconds)
    now = int(time.time())
    jti = str(uuid4())
    claims = {
        "sub": user_id,
        "jti": jti,
        "iss": SESSION_ISSUER,
        "aud": SESSION_AUDIENCE,
        "iat": now,
        "exp": now + ttl,
    }
    token = jwt.encode(claims, settings.session_secret, algorithm="HS256")
    return token, jti, ttl


def decode_access_token(token: str, settings) -> dict:
    _require_session_secret(settings)
    try:
        return jwt.decode(
            token,
            settings.session_secret,
            algorithms=["HS256"],
            issuer=SESSION_ISSUER,
            audience=SESSION_AUDIENCE,
            options={"require": ["exp", "iss", "aud", "sub", "jti"]},
        )
    except jwt.InvalidTokenError:
        raise _UNAUTHORIZED from None


def register(email: str, password: str, full_name: str | None, dsn_runtime: str,
             dsn_auth: str, settings, client_key: str) -> UserProfile:
    if _failure_limit_reached(client_key, settings):
        raise _UNAUTHORIZED
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        _record_failure(client_key, settings)
        raise HTTPException(status_code=422, detail="Invalid request")
    try:
        with plain_session(dsn_runtime) as conn:
            row = conn.execute(
                "SELECT app.register_user(%s, %s)", (email, full_name),
            ).fetchone()
    except psycopg.Error as exc:
        _record_failure(client_key, settings)
        if isinstance(exc, psycopg.errors.UniqueViolation):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            ) from None
        raise
    _clear_attempts(client_key)
    user_id = str(row[0])
    encoded = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=4)).decode()
    try:
        with auth_session(dsn_auth) as conn:
            conn.execute("SELECT app.auth_set_password(%s, %s)", (user_id, encoded))
    except Exception:
        _record_failure(client_key, settings)
        raise
    return UserProfile(
        id=user_id, email=email, full_name=full_name, is_active=True,
    )


def login(email: str, password: str, dsn_runtime: str, dsn_auth: str, settings,
          client_key: str) -> TokenResponse:
    if _failure_limit_reached(client_key, settings):
        raise _UNAUTHORIZED
    with auth_session(dsn_auth) as conn:
        row = conn.execute("SELECT user_id, password_hash FROM app.auth_lookup(%s)", (email,)).fetchone()
    if row is None or not _password_matches(password, row[1]):
        _record_failure(client_key, settings)
        raise _UNAUTHORIZED
    _clear_attempts(client_key)
    user_id = str(row[0])
    with runtime_session(user_id, dsn_runtime) as conn:
        profile = conn.execute(
            "SELECT id, email, full_name, is_active FROM workspace.users WHERE id = %s",
            (user_id,),
        ).fetchone()
    if profile is None or not profile[3]:
        raise _UNAUTHORIZED
    token, jti, ttl = create_access_token(user_id, settings)
    return TokenResponse(
        access_token=token, token_type="bearer", expires_in=ttl,
        user={"id": str(profile[0]), "email": str(profile[1]),
              "full_name": str(profile[2]) if profile[2] else None},
    )


def current_user(token: str, dsn_runtime: str, settings) -> str:
    """Return the server-verified user id for a session token.

    Rejects expired, tampered, blocklisted (logged out) and inactive tokens.
    """
    claims = decode_access_token(token, settings)
    user_id = _canonical_id(claims["sub"])
    jti = claims["jti"]
    with runtime_session(user_id, dsn_runtime) as conn:
        blocked = conn.execute(
            "SELECT 1 FROM workspace.session_blocklist WHERE jti = %s", (jti,)
        ).fetchone()
        if blocked is not None:
            raise _UNAUTHORIZED
        active = conn.execute(
            "SELECT is_active FROM workspace.users WHERE id = %s", (user_id,)
        ).fetchone()
        if active is None or not active[0]:
            raise _UNAUTHORIZED
    return user_id


def me(user_id: str, dsn_runtime: str) -> UserProfile:
    with runtime_session(user_id, dsn_runtime) as conn:
        row = conn.execute(
            "SELECT id, email, full_name, is_active FROM workspace.users WHERE id = %s",
            (user_id,),
        ).fetchone()
    if row is None:
        raise _UNAUTHORIZED
    return UserProfile(
        id=str(row[0]), email=str(row[1]),
        full_name=str(row[2]) if row[2] else None, is_active=bool(row[3]),
    )


def logout(token: str, dsn_runtime: str, settings) -> None:
    claims = decode_access_token(token, settings)
    user_id = _canonical_id(claims["sub"])
    jti = claims["jti"]
    expires_at = claims["exp"]
    with runtime_session(user_id, dsn_runtime) as conn:
        conn.execute(
            "INSERT INTO workspace.session_blocklist (jti, user_id, expires_at) "
            "VALUES (%s, %s, to_timestamp(%s)) "
            "ON CONFLICT (jti) DO UPDATE SET expires_at = to_timestamp(%s)",
            (jti, user_id, expires_at, expires_at),
        )
