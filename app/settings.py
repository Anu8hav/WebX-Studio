from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

_ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _default_ollama_url() -> str:
    if _parse_bool(os.getenv("USE_TEMPLATE_PREVIEW"), False):
        return ""
    raw = os.getenv("OLLAMA_BASE_URL", "").strip().rstrip("/")
    if raw.lower() == "preview":
        return ""
    return raw or "http://127.0.0.1:11434"


@dataclass(frozen=True)
class Settings:
    """Environment-driven runtime configuration for Site Studio Orchestrator."""

    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    app_host: str = field(default_factory=lambda: os.getenv("APP_HOST", "127.0.0.1"))
    app_port: int = field(default_factory=lambda: int(os.getenv("APP_PORT", "8000")))
    api_key: str = field(default_factory=lambda: os.getenv("API_KEY", ""))

    # Local Ollama (qwen2.5-coder:7b) is enabled by default for real AI generation.
    # Set USE_TEMPLATE_PREVIEW=true ONLY if you explicitly want built-in static templates.
    use_template_preview: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("USE_TEMPLATE_PREVIEW"), False)
        or os.getenv("OLLAMA_BASE_URL", "").strip().lower() == "preview"
    )
    ollama_base_url: str = field(default_factory=_default_ollama_url)
    ollama_model: str = field(
        default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
    )
    ollama_api_key: str = field(default_factory=lambda: os.getenv("OLLAMA_API_KEY", ""))
    ollama_think: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("OLLAMA_THINK"), False)
    )
    ollama_num_ctx: int = field(
        default_factory=lambda: max(2048, int(os.getenv("OLLAMA_NUM_CTX", "8192")))
    )
    model_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("MODEL_TIMEOUT_SECONDS", "180"))
    )

    # Storage & bounded orchestration limits
    state_dir: Path = field(
        default_factory=lambda: Path(os.getenv("SITE_STUDIO_STATE_DIR", "./state")).resolve()
    )
    max_repairs: int = field(
        default_factory=lambda: min(2, max(0, int(os.getenv("MAX_REPAIRS", "1"))))
    )
    max_runs_per_process: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUNS_PER_PROCESS", "4")))
    )
    max_run_duration_seconds: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUN_DURATION_SECONDS", "900")))
    )

    @property
    def database_path(self) -> Path:
        return self.state_dir / "orchestrator.sqlite3"

    @property
    def checkpoint_path(self) -> Path:
        return self.state_dir / "checkpoints.sqlite"

    def validate(self) -> None:
        """Fail fast on unsafe production settings or invalid timeouts."""
        if self.app_env == "production" and not self.api_key:
            raise RuntimeError("API_KEY is required when APP_ENV=production")
        if self.model_timeout_seconds <= 0:
            raise RuntimeError("MODEL_TIMEOUT_SECONDS must be positive")
        if self.ollama_num_ctx < 2048:
            raise RuntimeError("OLLAMA_NUM_CTX must be at least 2048")
