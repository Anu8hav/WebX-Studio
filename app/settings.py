from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

_ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _default_ollama_url() -> str:
    raw = os.getenv("OLLAMA_BASE_URL", "").strip().rstrip("/")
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
    # Agent Service targets port 8001 (Workspace Service runs on 8000; proposed Build Service on 8002).
    app_port: int = field(default_factory=lambda: int(os.getenv("APP_PORT", "8001")))
    api_key: str = field(default_factory=lambda: os.getenv("API_KEY", ""))

    # Integration adapter boundaries (local standalone vs authoritative remote Workspace Service)
    persistence_mode: str = field(
        default_factory=lambda: os.getenv("PERSISTENCE_MODE", "local").strip().lower() or "local"
    )
    workspace_service_url: str = field(
        default_factory=lambda: os.getenv("WORKSPACE_SERVICE_URL", "http://localhost:8000").strip().rstrip("/")
    )
    build_provider: str = field(
        default_factory=lambda: os.getenv("BUILD_PROVIDER", "static").strip().lower() or "static"
    )
    build_service_url: str = field(
        default_factory=lambda: os.getenv("BUILD_SERVICE_URL", "http://localhost:8002").strip().rstrip("/")
    )
    build_service_internal_key: str = field(
        default_factory=lambda: os.getenv("BUILD_SERVICE_INTERNAL_KEY", "").strip(), repr=False
    )
    internal_service_token: str = field(
        default_factory=lambda: os.getenv("INTERNAL_SERVICE_TOKEN", "").strip(), repr=False
    )
    build_service_read_timeout_seconds: float = field(
        default_factory=lambda: max(60.0, float(os.getenv("BUILD_SERVICE_READ_TIMEOUT_SECONDS", "1080")))
    )
    http_connect_timeout_seconds: float = field(
        default_factory=lambda: max(1.0, float(os.getenv("HTTP_CONNECT_TIMEOUT_SECONDS", "5")))
    )
    http_read_timeout_seconds: float = field(
        default_factory=lambda: max(1.0, float(os.getenv("HTTP_READ_TIMEOUT_SECONDS", "30")))
    )

    # Optional LangSmith tracing (redacted spans; gracefully degrades locally when unset/offline)
    langsmith_tracing: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("LANGSMITH_TRACING"), False)
    )
    langsmith_api_key: str = field(
        default_factory=lambda: os.getenv("LANGSMITH_API_KEY", "").strip()
    )
    langsmith_project: str = field(
        default_factory=lambda: os.getenv("LANGSMITH_PROJECT", "site-studio-orchestrator").strip()
    )
    langsmith_endpoint: str = field(
        default_factory=lambda: os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com").strip().rstrip("/")
    )

    # Local Ollama (qwen2.5-coder:7b) runs Supervisor, Architect, Tester, Debugger, and Quality.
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
    agent_model_provider: str = field(default_factory=lambda: os.getenv("AGENT_MODEL_PROVIDER", "qwen").strip().lower())
    azure_openai_endpoint: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_ENDPOINT", "").strip().rstrip("/"))
    azure_openai_deployment: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip())
    azure_openai_api_key: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_KEY", "").strip(), repr=False)
    azure_openai_max_output_tokens: int = field(default_factory=lambda: int(os.getenv("AZURE_OPENAI_MAX_OUTPUT_TOKENS", "8192")))
    qwen_provider: str = field(default_factory=lambda: os.getenv("QWEN_PROVIDER", "ollama").strip().lower())
    hf_space_id: str = field(default_factory=lambda: os.getenv("HF_SPACE_ID", "anu8hav/site-studio-qwen").strip())
    hf_token: str = field(default_factory=lambda: os.getenv("HF_TOKEN", "").strip())
    hf_api_name: str = field(default_factory=lambda: os.getenv("HF_API_NAME", "/generate").strip())
    qwen_model_id: str = field(default_factory=lambda: os.getenv("QWEN_MODEL_ID", "Qwen/Qwen2.5-Coder-7B-Instruct").strip())
    qwen_max_concurrency: int = field(default_factory=lambda: int(os.getenv("QWEN_MAX_CONCURRENCY", "1")))
    hf_queue_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("HF_QUEUE_TIMEOUT_SECONDS", "30")))
    hf_request_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("HF_REQUEST_TIMEOUT_SECONDS", "75")))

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
    gemini_max_output_tokens: int = field(
        default_factory=lambda: int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
    )
    gemini_min_gap_sec: float = field(
        default_factory=lambda: max(0.0, float(os.getenv("GEMINI_MIN_GAP_SEC", "13")))
    )

    # Storage & bounded orchestration limits (official spec: max 2 repair attempts per run)
    state_dir: Path = field(
        default_factory=lambda: Path(os.getenv("SITE_STUDIO_STATE_DIR", "./state")).resolve()
    )
    checkpoints_dir: Path = field(
        default_factory=lambda: Path(os.getenv("CHECKPOINTS_DIR", "./checkpoints")).resolve()
    )
    max_repairs: int = field(
        default_factory=lambda: min(2, max(0, int(os.getenv("MAX_REPAIRS", "2"))))
    )
    max_runs_per_process: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUNS_PER_PROCESS", "4")))
    )
    # Active execution timeout per invocation (human wait time at Gate 1/2 is excluded).
    max_run_duration_seconds: int = field(
        default_factory=lambda: max(1, int(os.getenv("MAX_RUN_DURATION_SECONDS", "1800")))
    )

    # Local no-Docker live preview runner (SQLAlchemy SQLite/PostgreSQL + httpx proxy).
    # Defaults to True in development for trusted local demos; False in production.
    enable_local_preview_runner: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("ENABLE_LOCAL_PREVIEW_RUNNER"),
            os.getenv("APP_ENV", "development").strip().lower() != "production",
        )
    )
    # Optional PostgreSQL URL for live preview. Leave blank to auto-create per-run SQLite DB via SQLAlchemy.
    preview_database_url: str = field(
        default_factory=lambda: os.getenv("PREVIEW_DATABASE_URL", "").strip()
    )
    preview_startup_timeout_seconds: float = field(
        default_factory=lambda: max(3.0, float(os.getenv("PREVIEW_STARTUP_TIMEOUT_SECONDS", "45")))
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

    @property
    def previews_dir(self) -> Path:
        return self.state_dir / "previews"

    def validate(self) -> None:
        """Fail fast on unsafe production settings or invalid integration configuration."""
        if self.app_env == "production" and not self.api_key:
            raise RuntimeError("API_KEY is required when APP_ENV=production")
        if self.app_env == "production" and self.enable_local_preview_runner:
            raise RuntimeError("ENABLE_LOCAL_PREVIEW_RUNNER must be false in production")
        if self.persistence_mode not in {"local", "remote"}:
            raise RuntimeError("PERSISTENCE_MODE must be 'local' or 'remote'")
        if self.persistence_mode == "remote" and not self.workspace_service_url:
            raise RuntimeError("WORKSPACE_SERVICE_URL is required when PERSISTENCE_MODE=remote")
        if self.build_provider not in {"static", "http", "daytona"}:
            raise RuntimeError("BUILD_PROVIDER must be 'static', 'http', or 'daytona'")
        if self.build_provider == "http" and not self.build_service_url:
            raise RuntimeError("BUILD_SERVICE_URL is required when BUILD_PROVIDER=http")
        if self.build_provider == "http" and not (self.build_service_internal_key or self.internal_service_token).strip():
            raise RuntimeError("INTERNAL_SERVICE_TOKEN is required when BUILD_PROVIDER=http")
        if self.persistence_mode == "remote" and not self.internal_service_token.strip():
            raise RuntimeError("INTERNAL_SERVICE_TOKEN is required when PERSISTENCE_MODE=remote")
        if self.build_service_read_timeout_seconds < 60:
            raise RuntimeError("BUILD_SERVICE_READ_TIMEOUT_SECONDS must be at least 60")
        if self.model_timeout_seconds <= 0:
            raise RuntimeError("MODEL_TIMEOUT_SECONDS must be positive")
        if self.ollama_num_ctx < 2048:
            raise RuntimeError("OLLAMA_NUM_CTX must be at least 2048")
        if not 1024 <= self.gemini_max_output_tokens <= 32768:
            raise RuntimeError("GEMINI_MAX_OUTPUT_TOKENS must be between 1024 and 32768")
        if self.gemini_min_gap_sec < 0:
            raise RuntimeError("GEMINI_MIN_GAP_SEC cannot be negative")
        if self.agent_model_provider not in {"qwen", "azure_foundry", "gemini"}:
            raise RuntimeError("AGENT_MODEL_PROVIDER must be qwen, azure_foundry or gemini")
        if self.agent_model_provider == "gemini" and not self.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required for Gemini-only agents")
        if self.agent_model_provider == "azure_foundry":
            endpoint = urlsplit(self.azure_openai_endpoint)
            if (endpoint.scheme != "https" or not endpoint.hostname
                    or not endpoint.hostname.endswith((".openai.azure.com", ".services.ai.azure.com"))
                    or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment
                    or endpoint.netloc != endpoint.hostname
                    or endpoint.path.rstrip("/") not in {"", "/openai/v1"}):
                raise RuntimeError("AZURE_OPENAI_ENDPOINT must be an Azure HTTPS resource root or /openai/v1 endpoint")
            if not self.azure_openai_api_key or not self.azure_openai_deployment:
                raise RuntimeError("AZURE_OPENAI_API_KEY and AZURE_OPENAI_DEPLOYMENT are required")
            if not 1024 <= self.azure_openai_max_output_tokens <= 32768:
                raise RuntimeError("AZURE_OPENAI_MAX_OUTPUT_TOKENS must be between 1024 and 32768")
        if self.qwen_provider not in {"ollama", "huggingface_gradio"}:
            raise RuntimeError("QWEN_PROVIDER must be 'ollama' or 'huggingface_gradio'")
        if self.agent_model_provider == "qwen" and self.qwen_provider == "huggingface_gradio":
            if not self.hf_token:
                raise RuntimeError("HF_TOKEN is required when QWEN_PROVIDER=huggingface_gradio")
            if not self.hf_space_id or not self.hf_api_name.startswith("/"):
                raise RuntimeError("HF_SPACE_ID and HF_API_NAME must identify a Gradio endpoint")
            if self.qwen_max_concurrency != 1:
                raise RuntimeError("QWEN_MAX_CONCURRENCY must be 1 for the hosted Space")
            if self.hf_queue_timeout_seconds <= 0 or self.hf_request_timeout_seconds <= 0:
                raise RuntimeError("HF queue and request deadlines must be positive")
