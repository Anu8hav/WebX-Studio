"""Disposable Daytona sandbox management.

Adapted from the Daytona foundation (reference commit 9f281cb, app/sandbox.py)
to the Daytona SDK 2.x ``v0`` API. Generated code runs only inside Daytona;
never on the orchestration host.

The Daytona client is constructed lazily: ``Daytona()`` itself needs no
credentials, and the authenticated ``v0`` client is only touched when a
sandbox is actually created. This fixes the unconditional initialization
problem so the service and its tests start without live Daytona credentials.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterator, Optional

from dotenv import load_dotenv
from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams
from daytona.v0.common.errors import DaytonaNotFoundError

from app.policy import validate_candidate_paths


# Explicit path avoids dotenv's find_dotenv() stack inspection, which breaks
# when the caller is stdin (for example, `@' ... '@ | python -`).
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

PROJECT_ROOT = "/tmp/webx-candidate"


class OperationDeadline(TimeoutError):
    """There is insufficient time or authority to start another sandbox step."""


@dataclass
class ExecutionResult:
    """Structured result from a sandbox command."""

    command: str
    exit_code: int
    output: str
    passed: bool


class DaytonaSandbox:
    """Manage isolated Daytona execution for Site-Studio."""

    DEFAULT_TIMEOUT = 120

    def __init__(self, client: Optional[object] = None, budget=None) -> None:
        # Daytona() constructor performs no authentication; credentials are only
        # required when the v0 client is used to create/delete a sandbox.
        self.client = client if client is not None else Daytona()
        self.sandbox = None
        self.budget = budget or (lambda seconds: seconds)

    def create(self, name: str | None = None, ttl_minutes: int | None = None) -> str:
        """Create a new disposable sandbox."""

        if self.sandbox is not None:
            raise RuntimeError("Sandbox already created")

        if name is None:
            self.sandbox = self.client.v0.create()
        else:
            self.sandbox = self.client.v0.create(
                CreateSandboxFromSnapshotParams(
                    name=name, public=False, env_vars={}, secrets={}, ttl_minutes=ttl_minutes,
                    auto_stop_interval=0,
                ),
                timeout=self.budget(60),
            )
        return self.sandbox.id

    def execute_result(
        self,
        command: str,
        timeout: int = DEFAULT_TIMEOUT,
        cwd: str | None = None,
    ) -> ExecutionResult:
        """Execute a command and return its exit status and output."""

        if self.sandbox is None:
            raise RuntimeError("No active sandbox")

        if not isinstance(timeout, int) or not 1 <= timeout <= 600:
            raise ValueError("Timeout must be between 1 and 600 seconds")

        result = self.sandbox.process.exec(
            command,
            cwd=cwd,
            timeout=self.budget(timeout),
        )

        return ExecutionResult(
            command=command,
            exit_code=result.exit_code,
            output=result.result,
            passed=result.exit_code == 0,
        )

    def execute(
        self,
        command: str,
        timeout: int = DEFAULT_TIMEOUT,
        cwd: str | None = None,
    ) -> str:
        """Execute a command, raising on nonzero exit status."""

        result = self.execute_result(command, timeout=timeout, cwd=cwd)
        if not result.passed:
            raise RuntimeError(
                f"Command failed (exit {result.exit_code}): {result.output}"
            )
        return result.output

    def upload_project(
        self,
        files: list[dict[str, str]],
    ) -> int:
        """Upload validated project files to the sandbox."""

        if self.sandbox is None:
            raise RuntimeError("No active sandbox")

        if not files:
            raise ValueError("No project files supplied")

        paths = [file["path"] for file in files]
        validate_candidate_paths(paths)

        for path in paths:
            relative = PurePosixPath(path)

            if (
                not path
                or "\\" in path
                or relative.is_absolute()
                or any(part in (".", "..") for part in path.split("/"))
                or ":" in path
            ):
                raise ValueError(f"Unsafe project path: {path}")

        if len(paths) != len(set(paths)):
            raise ValueError("Duplicate project file paths")

        root = PROJECT_ROOT

        self.sandbox.fs.create_folder(root, "755", request_timeout=self.budget(30))
        created_dirs = {root}

        for file in files:
            relative = PurePosixPath(file["path"])
            destination = str(PurePosixPath(root) / relative)

            parent = PurePosixPath(destination).parent
            directories = []

            while str(parent) != root:
                directories.append(str(parent))
                parent = parent.parent

            for directory in reversed(directories):
                if directory not in created_dirs:
                    self.sandbox.fs.create_folder(directory, "755", request_timeout=self.budget(30))
                    created_dirs.add(directory)

            content = file["content"]

            if not isinstance(content, str):
                raise TypeError(f"File content must be text: {file['path']}")

            self.sandbox.fs.upload_file(
                content.encode("utf-8"),
                destination,
                timeout=self.budget(30),
            )

        return len(files)

    def cleanup(self) -> None:
        """Delete the active sandbox.

        Never raises: a cleanup failure must not mask the original error or
        prevent the caller from learning why a build failed.
        """

        if self.sandbox is None:
            return
        sandbox = self.sandbox
        self.sandbox = None
        try:
            self.client.v0.delete(sandbox)
        except Exception:
            pass


@contextmanager
def sandbox_session(client: Optional[object] = None) -> Iterator[DaytonaSandbox]:
    """Create a sandbox and clean it up on exit (success or failure)."""

    runner = DaytonaSandbox(client)

    try:
        runner.create()
        yield runner
    finally:
        runner.cleanup()


def owned_sandbox(row, timeout: float):
    client = Daytona().v0
    sandbox = client.get(row["sandbox_id"] or row["sandbox_name"], request_timeout=timeout)
    if sandbox.name != row["sandbox_name"] or (row["sandbox_id"] and sandbox.id != row["sandbox_id"]):
        raise RuntimeError("Sandbox ownership could not be verified")
    return client, sandbox


def delete_owned_sandbox(row, remember_id, timeout: float) -> bool:
    try:
        client, sandbox = owned_sandbox(row, timeout / 2)
    except DaytonaNotFoundError:
        # A name lookup can miss a create whose response was lost or is delayed.
        return bool(row["sandbox_id"])
    remember_id(sandbox.id)
    try:
        client.delete(sandbox, timeout=timeout / 2, wait=True)
    except DaytonaNotFoundError:
        pass
    return True
