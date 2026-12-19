from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Environment-driven runtime configuration for Site Studio Orchestrator."""

    app_env: str = os.getenv("APP_ENV", "development")
    app_host: str = os.getenv("APP_HOST", "127.0.0.1")
    app_port: int = int(os.getenv("APP_PORT", "8000"))
    api_key: str = os.getenv("API_KEY", "")

    # Local Ollama (qwen2.5-coder:7b). Leave blank to use built-in preview adapter.
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "").strip().rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
    ollama_api_key: str = os.getenv("OLLAMA_API_KEY", "")
    ollama_think: bool = _parse_bool(os.getenv("OLLAMA_THINK"), False)
    ollama_num_ctx: int = max(2048, int(os.getenv("OLLAMA_NUM_CTX", "16384")))
    model_timeout_seconds: float = float(os.getenv("MODEL_TIMEOUT_SECONDS", "180"))

    # Storage & bounded orchestration limits
    state_dir: Path = Path(os.getenv("SITE_STUDIO_STATE_DIR", "./state")).resolve()
    max_repairs: int = min(2, max(0, int(os.getenv("MAX_REPAIRS", "1"))))
    max_runs_per_process: int = max(1, int(os.getenv("MAX_RUNS_PER_PROCESS", "4")))
    max_run_duration_seconds: int = max(
        1,
        int(os.getenv("MAX_RUN_DURATION_SECONDS", "900")),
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
