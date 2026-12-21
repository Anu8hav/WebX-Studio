"""Friendly cross-platform launcher for Site Studio Orchestrator (Python)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

import uvicorn

from app.settings import Settings


def _probe_ollama(base_url: str, model_name: str) -> str:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [str(m.get("name", "")) for m in data.get("models", [])]
        if any(m == model_name or m.startswith(f"{model_name}:") for m in models):
            return f"READY ({model_name} found at {base_url})"
        found = ", ".join(models[:5]) if models else "none"
        return (
            f"MODEL MISSING — Ollama is running, but '{model_name}' was not found "
            f"(installed: {found}). Run: ollama pull {model_name}"
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return (
            f"UNREACHABLE ({type(exc).__name__}) at {base_url}. "
            f"Start Ollama with: ollama serve  (and pull: ollama pull {model_name})"
        )


def main() -> None:
    if sys.version_info < (3, 11):
        print("Error: Python 3.11 or newer is required.", file=sys.stderr)
        sys.exit(1)

    settings = Settings()
    if settings.qwen_provider == "huggingface_gradio":
        mode = f"Hosted Qwen ({settings.qwen_model_id} @ {settings.hf_space_id})"
        ollama_status = "not used"
    else:
        mode = f"Ollama LIVE ({settings.ollama_model} @ {settings.ollama_base_url})"
        ollama_status = _probe_ollama(settings.ollama_base_url, settings.ollama_model)
    if settings.gemini_api_key:
        mode += f" + Gemini ({settings.gemini_coding_model})"

    print("=" * 72)
    print("  Site Studio Agent Orchestrator (Headless FastAPI / LangGraph)")
    print("=" * 72)
    print(f"  API Base URL : http://{settings.app_host}:{settings.app_port}/")
    print(f"  API Docs     : http://{settings.app_host}:{settings.app_port}/docs")
    print(f"  Health Check : http://{settings.app_host}:{settings.app_port}/health")
    print(f"  Model Mode   : {mode}")
    print(f"  Ollama Check : {ollama_status}")
    print("=" * 72)

    reload_enabled = settings.app_env == "development"
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=reload_enabled,
        reload_dirs=["app"] if reload_enabled else None,
        reload_excludes=["state/*", "checkpoints/*"] if reload_enabled else None,
    )


if __name__ == "__main__":
    main()
