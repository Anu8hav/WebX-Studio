"""Live Build Service auth + AI_Web contract compatibility check.

No mocks and no secrets/signed tokens printed. Starts the real FastAPI app
with uvicorn in a subprocess: once with the current (missing) internal key and
once with an ephemeral process-only key.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from app.models import BuildRequest, BuildResult, compute_source_hash
from app.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]
REQUEST_FIELDS = {
    "project_id",
    "run_id",
    "revision_id",
    "source_hash",
    "files",
    "acceptance_checks",
    "compliance_profile",
    "test_profile",
}
RESULT_FIELDS = {
    "build_id",
    "provider",
    "passed",
    "profile",
    "runtime_build",
    "database_persistence",
    "migration_status",
    "health_status",
    "preview_url",
    "checks",
    "diagnostics",
    "warning",
}


def _wait_health(port: int, proc: subprocess.Popen, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"uvicorn exited early with code {proc.returncode}")
        try:
            response = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"uvicorn on port {port} did not become healthy")


def _start_service(port: int, internal_key: str | None, state_dir: str) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["SITE_STUDIO_STATE_DIR"] = state_dir
    env["BUILD_SERVICE_INTERNAL_KEY"] = internal_key or ""
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _wait_health(port, proc)
    return proc


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def main(state_dir: str) -> None:
    settings = get_settings()
    print(
        "settings_loader "
        f"daytona_key_present={str(bool(os.getenv('DAYTONA_API_KEY'))).lower()} "
        f"daytona_key_length={len(os.getenv('DAYTONA_API_KEY', ''))} "
        f"internal_key_present={str(bool(settings.api_key)).lower()} "
        f"internal_key_length={len(settings.api_key)}",
        flush=True,
    )

    assert set(BuildRequest.model_fields) == REQUEST_FIELDS
    assert set(BuildResult.model_fields) == RESULT_FIELDS
    print("contract_fields=request_fields_match result_fields_match", flush=True)

    files = [
        {
            "path": "frontend/src/App.vue",
            "content": "<template><main>Contract check</main></template>",
        },
        {"path": "backend/requirements.txt", "content": "fastapi>=0.115\n"},
    ]
    canonical = [
        {
            "path": str(item["path"]).strip(),
            "content_hash": hashlib.sha256(item["content"].encode("utf-8")).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry["path"]).strip())
    ]
    independent_hash = hashlib.sha256(
        json.dumps(
            canonical,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    assert compute_source_hash(files) == independent_hash
    print("source_hash=matches_ai_web_algorithm", flush=True)

    missing_key_proc = _start_service(18012, None, state_dir)
    try:
        response = httpx.get(
            "http://127.0.0.1:18012/preview/status?run_id=contract-check",
            timeout=5.0,
        )
        print(f"auth_missing_configuration_status={response.status_code}", flush=True)
        assert response.status_code == 503
    finally:
        _stop(missing_key_proc)

    ephemeral_key = secrets.token_urlsafe(32)
    keyed_proc = _start_service(18013, ephemeral_key, state_dir)
    try:
        url = "http://127.0.0.1:18013/preview/status?run_id=contract-check"
        no_key = httpx.get(url, timeout=5.0)
        wrong_key = httpx.get(url, headers={"X-Internal-Service-Key": "wrong"}, timeout=5.0)
        correct_key = httpx.get(
            url,
            headers={"X-Internal-Service-Key": ephemeral_key},
            timeout=5.0,
        )
        print(
            "auth_configured "
            f"no_key={no_key.status_code} wrong_key={wrong_key.status_code} "
            f"correct_key={correct_key.status_code} body={correct_key.text}",
            flush=True,
        )
        assert no_key.status_code == 401
        assert wrong_key.status_code == 401
        assert correct_key.status_code == 200
        assert correct_key.json() == {"status": "not_started"}

        payload = {
            "project_id": "i06-contract-check",
            "run_id": "i06-contract-check",
            "revision_id": "rev-0",
            "source_hash": independent_hash,
            "files": [],
        }
        BuildRequest.model_validate(payload)
        build_response = httpx.post(
            "http://127.0.0.1:18013/builds",
            json=payload,
            headers={"X-Internal-Service-Key": ephemeral_key, "Idempotency-Key": str(uuid.uuid4())},
            timeout=15.0,
        )
        result = BuildResult.model_validate(build_response.json())
        print(
            "http_contract "
            f"status={build_response.status_code} passed={result.passed} "
            f"warning={result.warning} fields_match={set(result.model_dump()) == RESULT_FIELDS}",
            flush=True,
        )
        assert build_response.status_code == 200
        assert result.passed is False
        assert result.warning == "policy_failure"
        assert set(result.model_dump()) == RESULT_FIELDS
    finally:
        _stop(keyed_proc)

    print("contract_and_auth_result=passed", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as state_dir:
        main(state_dir)
