"""AI_Web HTTP contract tests for the Build Service.

Field sets and the source-hash algorithm mirror
``AI_Web/app/adapters/models.py`` at commit 9bfc6559. No live Daytona or
AI_Web import is needed: the contract is asserted locally and verification is
mocked.
"""

from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import BuildDiagnostic, BuildRequest, BuildResult, compute_source_hash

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
HEADERS = {"X-Internal-Service-Key": "test-build-key-123", "Idempotency-Key": "build-test-key"}


def _ai_web_source_hash(files: list[dict[str, str]]) -> str:
    canonical = [
        {
            "path": str(item.get("path", "")).strip(),
            "content_hash": hashlib.sha256(
                str(item.get("content", "")).encode("utf-8")
            ).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry.get("path", "")).strip())
    ]
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class TestAiWebContract:
    def test_dto_fields_match_ai_web(self):
        assert set(BuildRequest.model_fields) == REQUEST_FIELDS
        assert set(BuildResult.model_fields) == RESULT_FIELDS
        assert set(BuildDiagnostic.model_fields) == {"severity", "path", "line", "message"}

    def test_source_hash_matches_ai_web_algorithm(self):
        files = [
            {"path": "frontend/src/App.vue", "content": "<template>naïve</template>"},
            {"path": "backend/requirements.txt", "content": "fastapi>=0.115\n"},
        ]
        assert compute_source_hash(files) == _ai_web_source_hash(files)

    def test_uncommitted_candidate_is_verified_without_revision_check(self, monkeypatch):
        import app.main as main_module

        seen: dict = {}

        def fake_verify(files, **kwargs):
            seen["files"] = files
            return {
                "profile": "daytona_frontend_build",
                "passed": True,
                "failure_category": None,
                "checks": [
                    {"name": "runtime_policy", "passed": True, "detail": "ok"},
                    {"name": "frontend_build", "passed": True, "detail": "ok"},
                ],
            }

        monkeypatch.setattr(main_module, "verify_frontend_build", fake_verify)
        files = [
            {
                "path": "frontend/src/App.vue",
                "content": "<template><main>candidate</main></template>",
            }
        ]
        payload = {
            "project_id": "project-1",
            "run_id": "run-1",
            "revision_id": "local",
            "source_hash": _ai_web_source_hash(files),
            "files": files,
            "acceptance_checks": ["renders candidate"],
            "compliance_profile": {"label": "strict"},
            "test_profile": "http",
        }
        with TestClient(create_app()) as client:
            response = client.post("/builds", json=payload, headers=HEADERS)

        assert response.status_code == 200, response.text
        body = response.json()
        assert set(body) == RESULT_FIELDS
        assert body["passed"] is True
        assert body["runtime_build"] == "passed"
        assert body["preview_url"] is None
        assert body["warning"] == ""
        assert seen["files"] == files

    def test_invalid_payload_returns_422(self):
        with TestClient(create_app()) as client:
            response = client.post(
                "/builds",
                json={"project_id": "p", "run_id": "r"},
                headers=HEADERS,
            )
        assert response.status_code == 422

    def test_malformed_json_returns_422(self):
        with TestClient(create_app()) as client:
            response = client.post(
                "/builds",
                content=b"{not json",
                headers={**HEADERS, "Content-Type": "application/json"},
            )
        assert response.status_code == 422
