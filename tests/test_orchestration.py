from __future__ import annotations

import io
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app import prompts
from app.main import create_app
from app.model import LocalPreviewModel, strip_markdown_fences
from app.policy import (
    unsupported_stack_requested,
    validate_candidate_paths,
    validate_dependency_manifest,
)
from app.preview_templates import build_architecture_contract, build_candidate_bundle
from app.settings import Settings
from app.store import RunStore
from app.verification import verify_candidate
from app.zip_export import build_zip_bytes


class PolicyAndPromptTests(unittest.TestCase):
    def test_prompts_follow_costar_structure(self) -> None:
        required = ("Context:", "Objective:", "Style:", "Tone:", "Audience:", "Response:")
        for template in (
            prompts.SUPERVISOR,
            prompts.ARCHITECT,
            prompts.GENERATOR,
            prompts.TESTER,
            prompts.DEBUGGER,
            prompts.QUALITY,
        ):
            for section in required:
                self.assertIn(section, template)

    def test_stack_policy_gate(self) -> None:
        self.assertTrue(unsupported_stack_requested("Build this with Next.js"))
        self.assertTrue(unsupported_stack_requested("Use Django for the backend"))
        self.assertFalse(unsupported_stack_requested("Build a Vue.js and FastAPI catalog"))
        self.assertFalse(unsupported_stack_requested("Use FastAPI, not Django"))

    def test_path_traversal_and_manifest_allowlists(self) -> None:
        with self.assertRaises(ValueError):
            validate_candidate_paths(["backend/../../secret.py"])
        with self.assertRaises(ValueError):
            validate_dependency_manifest("backend/requirements.txt", "fastapi\nrequests\n")
        validate_dependency_manifest(
            "frontend/package.json",
            '{"dependencies":{"vue":"^3.5.0"},"devDependencies":{"vite":"^6.0.0","@vitejs/plugin-vue":"^5.2.0"}}',
        )

    def test_strip_markdown_fences(self) -> None:
        raw = '```json\n{"summary":"ok","clarifying_questions":[]}\n```'
        self.assertEqual(strip_markdown_fences(raw), '{"summary":"ok","clarifying_questions":[]}')


class VerificationAndZipTests(unittest.TestCase):
    def test_generated_bundle_passes_static_checks_and_exports_zip(self) -> None:
        prompt = "Build a product catalog with name, price, and category filter."
        plan = build_architecture_contract(prompt)
        bundle = build_candidate_bundle(prompt, plan)
        verification = verify_candidate(bundle["files"], plan["acceptance_checks"])
        self.assertTrue(verification["passed"], verification["checks"])
        self.assertEqual(verification["runtime_build"], "not_run")
        self.assertEqual(verification["database_persistence"], "not_run")
        self.assertTrue(any(f["path"] == "frontend/preview.html" for f in bundle["files"]))

        zip_data = build_zip_bytes(bundle["files"])
        with zipfile.ZipFile(io.BytesIO(zip_data), "r") as zf:
            self.assertIn("frontend/preview.html", zf.namelist())
            self.assertIn("backend/app/main.py", zf.namelist())


class StoreTests(unittest.TestCase):
    def test_idempotency_and_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory) / "runs.sqlite3")
            req = {"prompt": "Build a task tracker"}
            first_id, replay1 = store.create_run("r1", "p1", "local", req, req, "key-12345678")
            second_id, replay2 = store.create_run("r2", "p1", "local", req, req, "key-12345678")
            self.assertEqual(first_id, second_id)
            self.assertFalse(replay1)
            self.assertTrue(replay2)
            with self.assertRaises(ValueError):
                store.create_run("r3", "p1", "local", {"prompt": "Other"}, {}, "key-12345678")


class ApiWorkflowTests(unittest.TestCase):
    def test_end_to_end_run_with_preview_and_zip_export(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            application = create_app(Settings(state_dir=Path(directory)), LocalPreviewModel())
            with TestClient(application) as client:
                self.assertEqual(client.get("/healthz").status_code, 200)
                self.assertEqual(client.get("/v1/meta").status_code, 200)
                self.assertEqual(client.get("/v1/benchmark/tasks").status_code, 200)

                bad = client.post(
                    "/v1/runs",
                    headers={"Idempotency-Key": "bad-stack-12345"},
                    json={"project_id": "proj", "base_revision": "local", "prompt": "Build a React app please."},
                )
                self.assertEqual(bad.status_code, 422)

                created = client.post(
                    "/v1/runs",
                    headers={"Idempotency-Key": "good-run-12345"},
                    json={"project_id": "proj", "base_revision": "local", "prompt": "Build a product catalog with name, price, and category filter."},
                )
                self.assertEqual(created.status_code, 202)
                run_id = created.json()["run_id"]

                def wait_for(expected: str) -> dict[str, Any]:
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        res = client.get(f"/v1/runs/{run_id}").json()
                        if res["status"] == expected:
                            return res
                        if res["status"] in {"failed", "rejected"}:
                            self.fail(f"Unexpected terminal state: {res}")
                        time.sleep(0.05)
                    self.fail(f"Timed out waiting for {expected}")

                wait_for("awaiting_plan")
                self.assertEqual(
                    client.post(f"/v1/runs/{run_id}/plan-approval", json={"approved": True}).status_code,
                    200,
                )
                wait_for("awaiting_review")

                export_res = client.get(f"/v1/runs/{run_id}/export.zip")
                self.assertEqual(export_res.status_code, 200)
                self.assertEqual(export_res.headers["content-type"], "application/zip")

                self.assertEqual(
                    client.post(f"/v1/runs/{run_id}/review", json={"approved": True}).status_code,
                    200,
                )
                completed = wait_for("approved")
                self.assertFalse(completed["state"]["export_eligible"])


if __name__ == "__main__":
    unittest.main()
