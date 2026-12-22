"""Build Service configuration.

Values come from environment variables (and an optional local .env next to this
package). Environment is read at instantiation time (not import time) so tests
can monkeypatch variables and rebuild settings. No credentials are required to
import or start the service; they are only needed for live Daytona operations.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# Explicit path avoids dotenv's find_dotenv() stack inspection, which breaks
# when the caller is stdin (for example, `@' ... '@ | python -`).
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: _env("APP_ENV", "development"))
    app_host: str = field(default_factory=lambda: _env("APP_HOST", "127.0.0.1"))
    app_port: int = field(default_factory=lambda: int(_env("APP_PORT", "8002")))
    api_key: str = field(default_factory=lambda: _env("BUILD_SERVICE_INTERNAL_KEY", ""))
    max_request_bytes: int = field(default_factory=lambda: max(1, int(_env("MAX_REQUEST_BYTES", "1048576"))))
    max_files: int = field(default_factory=lambda: max(1, int(_env("MAX_BUILD_FILES", "200"))))
    max_file_bytes: int = field(default_factory=lambda: max(1, int(_env("MAX_FILE_BYTES", "1048576"))))
    build_timeout_seconds: int = field(default_factory=lambda: max(1, int(_env("BUILD_TIMEOUT_SECONDS", "600"))))
    max_concurrent_builds: int = field(default_factory=lambda: max(1, int(_env("MAX_CONCURRENT_BUILDS", "4"))))
    preview_ttl_seconds: int = field(default_factory=lambda: max(60, int(_env("PREVIEW_TTL_SECONDS", "3600"))))
    preview_domain: str = field(default_factory=lambda: _env("DAYTONA_PREVIEW_DOMAIN", "proxy.daytona.work"))
    state_dir: Path = field(default_factory=lambda: Path(_env("SITE_STUDIO_STATE_DIR", "./state")).resolve())

    def validate(self) -> None:
        if self.app_env == "production" and not self.api_key:
            raise RuntimeError("BUILD_SERVICE_INTERNAL_KEY is required when APP_ENV=production")
        if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", self.preview_domain):
            raise RuntimeError("DAYTONA_PREVIEW_DOMAIN must be a DNS domain")


@lru_cache
def get_settings() -> Settings:
    return Settings()
