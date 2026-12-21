"""Shared database boundary: validated DSNs, separate roles, scoped identity."""
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from app.config import get_settings


class DatabaseUnavailable(Exception):
    """Safe, client-facing reason for a database configuration or connection failure."""


def _validate_dsn(dsn: str, label: str) -> str:
    if not isinstance(dsn, str) or not dsn.strip():
        raise DatabaseUnavailable(f"{label} is not configured")
    try:
        conninfo_to_dict(dsn)
    except (TypeError, ValueError, psycopg.Error):
        raise DatabaseUnavailable(f"{label} is invalid") from None
    return dsn


def get_database_settings() -> tuple[str, str]:
    try:
        settings = get_settings()
    except ValidationError:
        raise DatabaseUnavailable("Database configuration is invalid") from None

    runtime_dsn = _validate_dsn(settings.runtime_database_dsn, "RUNTIME_DATABASE_DSN")
    auth_dsn = _validate_dsn(settings.auth_database_dsn, "AUTH_DATABASE_DSN")
    try:
        runtime_user = conninfo_to_dict(runtime_dsn).get("user")
        auth_user = conninfo_to_dict(auth_dsn).get("user")
    except (ValueError, psycopg.Error):
        raise DatabaseUnavailable("Database configuration is invalid") from None
    if runtime_dsn == auth_dsn or runtime_user == auth_user:
        raise DatabaseUnavailable("Authentication and runtime database roles must differ")
    return runtime_dsn, auth_dsn


@contextmanager
def _connect(dsn: str, label: str) -> Iterator[psycopg.Connection]:
    # One short-lived connection per unit of work; no pool until load requires one.
    try:
        conn = psycopg.connect(_validate_dsn(dsn, label), connect_timeout=5)
    except psycopg.Error:
        raise DatabaseUnavailable(f"{label} is unavailable") from None
    with conn:
        yield conn


@contextmanager
def auth_session(dsn: str | None = None) -> Iterator[psycopg.Connection]:
    if dsn is None:
        _, dsn = get_database_settings()
    with _connect(dsn, "AUTH_DATABASE_DSN") as conn:
        yield conn


@contextmanager
def plain_session(dsn: str | None = None) -> Iterator[psycopg.Connection]:
    """Short-lived runtime connection with no server-set identity.

    Used for pre-authentication writes (registration) where no app.user_id
    exists yet. RLS policies that do not reference current_user_id (for example
    open user self-registration) still apply; every other table stays protected.
    """
    if dsn is None:
        dsn, _ = get_database_settings()
    with _connect(dsn, "RUNTIME_DATABASE_DSN") as conn:
        with conn.transaction():
            yield conn


@contextmanager
def runtime_session(
    user_id: str,
    dsn: str | None = None,
    *,
    is_platform_admin: bool = False,
) -> Iterator[psycopg.Connection]:
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("verified user id required")
    if not isinstance(is_platform_admin, bool):
        raise ValueError("admin flag must be server-controlled")
    if dsn is None:
        dsn, _ = get_database_settings()
    with _connect(dsn, "RUNTIME_DATABASE_DSN") as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.user_id', %s, true)", (user_id,))
            # Admin status is a trusted-server fact, never a request parameter.
            conn.execute(
                "SELECT set_config('app.is_platform_admin', %s, true)",
                ("true" if is_platform_admin else "false",),
            )
            yield conn


def check_database() -> None:
    runtime_dsn, auth_dsn = get_database_settings()
    for dsn, label in (
        (runtime_dsn, "RUNTIME_DATABASE_DSN"),
        (auth_dsn, "AUTH_DATABASE_DSN"),
    ):
        with _connect(dsn, label) as conn:
            conn.execute("SELECT 1")
