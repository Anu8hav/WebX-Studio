"""Workspace-controlled internal service and delegated identity verification."""
from dataclasses import dataclass
import hmac
from uuid import UUID

from cryptography.hazmat.primitives import serialization
from fastapi import Depends, Header, HTTPException, Request, status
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
    jti: str


def _uuid_claim(value: object) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise _UNAUTHORIZED from None


def _text_claim(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _UNAUTHORIZED
    return value.strip()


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
) -> str:
    configured = settings.internal_service_key.strip()
    if not configured:
        raise HTTPException(status_code=503, detail="Service authentication unavailable")
    if not hmac.compare_digest(x_internal_service_key or "", configured):
        raise _UNAUTHORIZED
    return settings.internal_service_identity


def _decode_and_verify(
    *,
    token: str,
    settings: Settings,
    expected_scope: str | None,
) -> DelegationIdentity:
    try:
        claims = jwt.decode(
            token,
            _public_key(settings),
            algorithms=["RS256"],
            issuer=settings.delegation_issuer,
            audience=settings.delegation_audience,
            options={"require": ["iat", "exp", "iss", "aud", "sub", "jti", "service", "scope", "user", "workspace", "project", "run", "base_revision"]},
        )
    except jwt.InvalidTokenError:
        raise _UNAUTHORIZED from None

    service = _text_claim(claims.get("service"))
    allowed = {s.strip() for s in settings.delegation_authorized_services.split(",") if s.strip()}
    if service not in allowed or service != settings.internal_service_identity:
        raise _UNAUTHORIZED

    scope = _text_claim(claims.get("scope"))
    scopes = set(scope.split())
    if not scopes or not scopes <= settings.delegation_allowed_scopes:
        raise _UNAUTHORIZED
    if expected_scope is not None and expected_scope not in scopes:
        raise _UNAUTHORIZED

    user_id = _uuid_claim(claims.get("sub"))
    if _uuid_claim(claims.get("user")) != user_id:
        raise _UNAUTHORIZED

    if (any(type(claims[k]) is not int for k in ("exp", "iat"))
            or claims["exp"] <= claims["iat"]
            or claims["exp"] - claims["iat"] > settings.delegation_ttl_seconds):
        raise _UNAUTHORIZED
    identity = DelegationIdentity(
        user_id=user_id,
        workspace_id=_uuid_claim(claims.get("workspace")),
        run_id=_uuid_claim(claims.get("run")),
        project_id=_uuid_claim(claims.get("project")),
        base_revision=_uuid_claim(claims.get("base_revision")),
        service=service,
        scope=scope,
        jti=_text_claim(claims.get("jti")),
    )
    from app.delegation_service import validate_persisted_delegation
    validate_persisted_delegation(identity)
    return identity


def reject_mixed_credentials(request: Request) -> None:
    if "authorization" in request.headers and any(
        name in request.headers for name in ("x-delegation", "x-internal-service-key")
    ):
        raise _UNAUTHORIZED


def verify_delegation(
    x_delegation: str = Header(..., alias="X-Delegation"),
    settings: Settings = Depends(get_settings),
) -> DelegationIdentity:
    # Backward-compatible default: read scope.
    return _decode_and_verify(token=x_delegation, settings=settings, expected_scope=settings.delegation_read_scope)


def verify_read_delegation(
    x_delegation: str = Header(default="", alias="X-Delegation"),
    settings: Settings = Depends(get_settings),
) -> DelegationIdentity:
    return _decode_and_verify(token=x_delegation, settings=settings, expected_scope=settings.delegation_read_scope)


def verify_candidate_write_delegation(
    x_delegation: str = Header(default="", alias="X-Delegation"),
    settings: Settings = Depends(get_settings),
) -> DelegationIdentity:
    return _decode_and_verify(token=x_delegation, settings=settings, expected_scope=settings.delegation_candidate_write_scope)
