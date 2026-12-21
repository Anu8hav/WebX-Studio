"""Internal service authentication for the Build Service.

Protected operations (builds, preview lifecycle) require the
``X-Internal-Service-Key`` header matching ``BUILD_SERVICE_INTERNAL_KEY``.
``GET /health`` and ``GET /ready`` are public liveness/readiness endpoints and
never require authentication or expose secrets.
"""

from __future__ import annotations

import hmac

from fastapi import Depends, Header, HTTPException, status

from app.settings import Settings, get_settings


_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Unauthorized",
    headers={"WWW-Authenticate": "ApiKey"},
)


def verify_internal_service_key(
    x_internal_service_key: str | None = Header(
        default=None, alias="X-Internal-Service-Key"
    ),
    settings: Settings = Depends(get_settings),
) -> None:
    """Require the internal service key for protected operations.

    Raises 503 when authentication is not configured (production without a key)
    and 401 on a missing or wrong key. Comparison is constant-time.
    """
    if not settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service authentication unavailable",
        )
    supplied = (x_internal_service_key or "").encode("utf-8")
    expected = settings.api_key.encode("utf-8")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise _UNAUTHORIZED
