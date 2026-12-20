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
    return raw or "http://localhost:11434"


def _default_local_model() -> str:
    return (
        os.getenv("LOCAL_MODEL", "").strip()
        or os.getenv("OLLAMA_MODEL", "").strip()
        or "qwen2.5-coder:7b"
    )


@dataclass(frozen=True)
class Settings:
    """Environment-driven runtime configuration for Site Studio Orchestrator."""

    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    app_host: str = field(default_factory=lambda: os.getenv("APP_HOST", "127.0.0.1"))
    app_port: int = field(default_factory=lambda: int(os.getenv("APP_PORT", "8000")))
    api_key: str = field(default_factory=lambda: os.getenv("API_KEY", ""))

    # Local Ollama (qwen2.5-coder:7b) runs Supervisor, Architect, Tester, Debugger, and Quality.
    # Set USE_TEMPLATE_PREVIEW=true ONLY if you explicitly want built-in static templates.
    use_template_preview: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("USE_TEMPLATE_PREVIEW"), False)
        or os.getenv("OLLAMA_BASE_URL", "").strip().lower() == "preview"
    )
    ollama_base_url: str = field(default_factory=_default_ollama_url)
    ollama_model: str = field(default_factory=_default_local_model)
    ollama_api_key: str = field(default_factory=lambda: os.getenv("OLLAMA_API_KEY", ""))
    ollama_keep_alive: str = field(
        default_factory=lambda: os.getenv("OLLAMA_KEEP_ALIVE", "10m")
    )
    ollama_think: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("OLLAMA_THINK"), False)
    )
    ollama_num_ctx: int = field(
        default_factory=lambda: max(2048, int(os.getenv("OLLAMA_NUM_CTX", "8192")))
    )
    model_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("MODEL_TIMEOUT_SECONDS", "180"))
    )

    # Cloud Gemini API free tier (used ONLY by Codegen and Debugger retry >= 2 escalation)
    gemini_api_key: str = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip()
    )
    gemini_coding_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_CODING_MODEL", "gemini-helium").strip()
        or "gemini-helium"
    )
    gemini_fallback_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite"
    )
    gemini_min_gap_sec: float = field(
        default_factory=lambda: max(0.0, float(os.getenv("GEMINI_MIN_GAP_SEC", "13")))
    )

    # Storage & bounded orchestration limits
    state_dir: Path = field(
        default_factory=lambda: Path(os.getenv("SITE_STUDIO_STATE_DIR", "./state")).resolve()
    )
    checkpoints_dir: Path = field(
        default_factory=lambda: Path(os.getenv("CHECKPOINTS_DIR", "./checkpoints")).resolve()
    )
    max_repairs: int = field(
        default_factory=lambda: min(3, max(0, int(os.getenv("MAX_REPAIRS", "2"))))
    )
    max_runs_per_process: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUNS_PER_PROCESS", "4")))
    )
    max_run_duration_seconds: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUN_DURATION_SECONDS", "900")))
    )

    @property
    def local_model(self) -> str:
        return self.ollama_model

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
        if self.gemini_min_gap_sec < 0:
            raise RuntimeError("GEMINI_MIN_GAP_SEC cannot be negative")
