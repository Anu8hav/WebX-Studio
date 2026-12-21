"""Workspace-controlled internal service and delegated identity verification."""
from dataclasses import dataclass
import hmac
from uuid import UUID

from cryptography.hazmat.primitives import serialization
from fastapi import Depends, Header, HTTPException, status
import jwt

from app.config import Settings, get_settings

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Unauthorized",
)


@dataclass(frozen=True)
class DelegationIdentity:
    user_id: str
    workspace_id: str
    run_id: str
    project_id: str
    base_revision: str
    service: str
    scope: str


def _uuid_claim(value: object) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise _UNAUTHORIZED from None


def _public_key(settings: Settings):
    if not settings.delegation_public_key.strip():
        raise HTTPException(status_code=503, detail="Delegation verification unavailable")
    pem = settings.delegation_public_key.strip().replace("\\n", "\n")
    try:
        return serialization.load_pem_public_key(pem.encode("utf-8"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=503, detail="Delegation verification unavailable") from None


def verify_internal_service_key(
    x_internal_service_key: str | None = Header(default=None, alias="X-Internal-Service-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.internal_service_key:
        raise HTTPException(status_code=503, detail="Service authentication unavailable")
    supplied = (x_internal_service_key or "").encode("utf-8")
    expected = settings.internal_service_key.encode("utf-8")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise _UNAUTHORIZED


def verify_delegation(
    x_delegation: str | None = Header(default=None, alias="X-Delegation"),
    settings: Settings = Depends(get_settings),
) -> DelegationIdentity:
    if not x_delegation:
        raise _UNAUTHORIZED

    services = [item.strip() for item in settings.delegation_authorized_services.split(",") if item.strip()]
    if not services or not settings.delegation_read_scope:
        raise HTTPException(status_code=503, detail="Delegation policy unavailable")
    required = (
        "exp", "iss", "aud", "sub", "service", "scope",
        "project_id", "workspace_id", "run_id", "base_revision",
    )
    try:
        claims = jwt.decode(
            x_delegation,
            _public_key(settings),
            algorithms=["RS256"],
            issuer=settings.delegation_issuer,
            audience=settings.delegation_audience,
            options={"require": required},
        )
    except jwt.InvalidTokenError:
        raise _UNAUTHORIZED from None

    service = claims.get("service")
    scope = claims.get("scope")
    if service not in services or scope != settings.delegation_read_scope:
        raise _UNAUTHORIZED

    return DelegationIdentity(
        user_id=_uuid_claim(claims.get("sub")),
        workspace_id=_uuid_claim(claims.get("workspace_id")),
        run_id=_uuid_claim(claims.get("run_id")),
        project_id=_uuid_claim(claims.get("project_id")),
        base_revision=_uuid_claim(claims.get("base_revision")),
        service=service,
        scope=scope,
    )
