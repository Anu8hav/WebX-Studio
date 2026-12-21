"""Runtime verification tests with mocked Daytona sandbox.

Fully mocked: no Daytona credentials required. Mirrors the reference
tests/test_runtime_integration.py structure adapted to this service.
"""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from app.runtime_verification import verify_frontend_build
from app.sandbox import sandbox_session


def _candidate_files(*, broken: bool = False):
    app_content = (
        "<template><main>{{ broken }}</main></template>"
        if broken
        else "<template><main>Fixed</main></template>"
    )
    return [
        {
            "path": "frontend/package.json",
            "content": '{"scripts":{"build":"vite build"},"dependencies":{"vue":"^3.5.0"},"devDependencies":{"vite":"^6.0.0","@vitejs/plugin-vue":"^5.2.0"}}',
        },
        {"path": "frontend/index.html", "content": "<div id='app'></div><script type='module' src='/src/main.js'></script>"},
        {"path": "frontend/vite.config.js", "content": "import vue from '@vitejs/plugin-vue'; export default { plugins:[vue()] };"},
        {"path": "frontend/src/main.js", "content": "import { createApp } from 'vue'; import App from './App.vue'; createApp(App).mount('#app');"},
        {"path": "frontend/src/App.vue", "content": app_content},
        {"path": "backend/requirements.txt", "content": "fastapi>=0.115\n"},
        {"path": "backend/app/main.py", "content": "from fastapi import FastAPI\napp = FastAPI()\n"},
        {"path": "backend/app/schemas.py", "content": "from pydantic import BaseModel\n"},
        {"path": "backend/migrations/README.md", "content": "Migration instructions.\n"},
        {"path": "backend/seed.py", "content": "def seed() -> None:\n    pass\n"},
        {"path": "backend/tests/test_api.py", "content": "def test_health() -> None:\n    assert True\n"},
    ]


class FakeRunner:
    def __init__(self, *, commands=None):
        self.sandbox = Mock()
        self.sandbox.get_work_dir.return_value = "/workspace"
        self.commands = commands or {}

    def upload_project(self, files):
        return len(files)

    def execute_result(self, command, cwd=None, timeout=120):
        for needle, response in self.commands.items():
            if needle in command:
                return response
        return Mock(command=command, exit_code=0, output="ok", passed=True)


class FakeSession:
    def __init__(self, runner):
        self._runner = runner

    def __enter__(self):
        return self._runner

    def __exit__(self, exc_type, exc, tb):
        return False


class RuntimeVerificationTests(unittest.TestCase):
    def test_policy_failure_skips_daytona(self):
        with patch("app.runtime_verification.sandbox_session") as session:
            result = verify_frontend_build([{"path": "frontend/package.json", "content": "{bad"}])
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "policy_failure")
        session.assert_not_called()

    def test_successful_runtime_build(self):
        runner = FakeRunner()
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertTrue(result["passed"])
        self.assertIsNone(result["failure_category"])
        self.assertEqual(
            [c["name"] for c in result["checks"]],
            [
                "runtime_policy",
                "npm_install",
                "frontend_build",
                "python_dependencies",
                "backend_import",
                "backend_tests",
            ],
        )

    def test_install_failure_is_classified(self):
        runner = FakeRunner(
            commands={
                "npm install": Mock(command="npm install", exit_code=1, output="npm ERR! missing dep", passed=False)
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "install_failure")

    def test_build_failure_is_classified(self):
        runner = FakeRunner(
            commands={
                "npm run build": Mock(command="npm run build", exit_code=1, output="src/App.vue:1:1 error", passed=False)
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "build_failure")

    def test_pip_install_failure_is_classified(self):
        runner = FakeRunner(
            commands={
                "pip install": Mock(command="pip install", exit_code=1, output="ERROR: no matching distribution", passed=False)
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "install_failure")

    def test_backend_import_failure_is_classified(self):
        runner = FakeRunner(
            commands={
                'import app.main': Mock(
                    command='python -c "import app.main"',
                    exit_code=1,
                    output="ModuleNotFoundError: No module named 'fastapi'",
                    passed=False,
                )
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "build_failure")

    def test_backend_test_failure_is_classified(self):
        runner = FakeRunner(
            commands={
                "pytest -q": Mock(command="pytest -q", exit_code=1, output="FAILED tests/test_api.py", passed=False)
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "test_failure")

    def test_infrastructure_failure_is_classified(self):
        with patch("app.runtime_verification.sandbox_session", side_effect=RuntimeError("daytona down")):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "infrastructure_failure")
        self.assertEqual(result["checks"][-1]["name"], "runtime_infrastructure")

    def test_network_install_failure_is_not_candidate_attributable(self):
        commands = []

        class CountingRunner(FakeRunner):
            def execute_result(self, command, cwd=None, timeout=120):
                commands.append(command)
                return super().execute_result(command, cwd, timeout)

        runner = CountingRunner(
            commands={
                "npm install": Mock(command="npm install", exit_code=1, output="npm ERR! network ETIMEDOUT", passed=False)
            }
        )
        with patch(
            "app.runtime_verification.sandbox_session",
            return_value=FakeSession(runner),
        ):
            result = verify_frontend_build(_candidate_files(broken=False))
        self.assertFalse(result["passed"])
        self.assertEqual(result["failure_category"], "infrastructure_failure")
        self.assertTrue(
            any(check["name"] == "runtime_infrastructure" for check in result["checks"])
        )
        self.assertEqual(commands, ["npm install --ignore-scripts --no-audit --no-fund"])

    def test_unapproved_backend_dependency_skips_daytona(self):
        files = _candidate_files(broken=False)
        for index, file in enumerate(files):
            if file["path"] == "backend/requirements.txt":
                files[index] = {"path": file["path"], "content": "requests>=2.0\n"}
        with patch("app.runtime_verification.sandbox_session") as session:
            result = verify_frontend_build(files)
        self.assertEqual(result["failure_category"], "policy_failure")
        session.assert_not_called()


class SandboxCleanupTests(unittest.TestCase):
    def test_context_manager_cleans_up_on_failure(self):
        runner = Mock()
        runner.create.return_value = "sbx-1"
        with patch("app.sandbox.DaytonaSandbox", return_value=runner):
            with self.assertRaises(RuntimeError):
                with sandbox_session():
                    raise RuntimeError("boom")
        runner.create.assert_called_once()
        runner.cleanup.assert_called_once()
