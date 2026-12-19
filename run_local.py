"""Friendly cross-platform launcher for Site Studio Orchestrator (Python)."""

from __future__ import annotations

import sys
import uvicorn

from app.settings import Settings


def main() -> None:
    if sys.version_info < (3, 11):
        print("Error: Python 3.11 or newer is required.", file=sys.stderr)
        sys.exit(1)

    settings = Settings()
    mode = (
        f"Ollama live ({settings.ollama_model} @ {settings.ollama_base_url})"
        if settings.ollama_base_url
        else "Local Preview Adapter (set OLLAMA_BASE_URL in .env to use qwen2.5-coder:7b)"
    )

    print("=" * 68)
    print("  Site Studio Agent Orchestrator (Python / FastAPI / LangGraph)")
    print("=" * 68)
    print(f"  Workspace UI : http://{settings.app_host}:{settings.app_port}/")
    print(f"  API Docs     : http://{settings.app_host}:{settings.app_port}/docs")
    print(f"  Health Check : http://{settings.app_host}:{settings.app_port}/healthz")
    print(f"  Model Mode   : {mode}")
    print("=" * 68)

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=(settings.app_env == "development"),
    )


if __name__ == "__main__":
    main()
