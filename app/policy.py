from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

from app.schemas import UNSUPPORTED_STACK_MESSAGE

_UNSUPPORTED_STACKS = re.compile(
    r"\b("
    r"react(?:\.js)?|next(?:\.js)?|express(?:\.js)?|node(?:\.js)?|django|flask|angular|"
    r"svelte(?:kit)?|rails|spring(?:\s+boot)?|asp\.net|laravel|nest(?:\.js)?|"
    r"ruby\s+on\s+rails|phoenix"
    r")\b",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:not|avoid|without|instead of|rather than|excluding)\s*$", re.I)

ALLOWED_ROOTS = ("frontend/", "backend/", "tests/")
ALLOWED_ROOT_FILES = {"README.md"}
ALLOWED_NPM_DEPENDENCIES = {
    "vue",
    "vite",
    "@vitejs/plugin-vue",
}
ALLOWED_PYTHON_DEPENDENCIES = {
    "fastapi",
    "python-multipart",
    "uvicorn",
    "pydantic",
    "sqlalchemy",
    "alembic",
    "psycopg",
    "pytest",
    "httpx",
}
_BLOCKED_SUFFIXES = {".env", ".pem", ".key", ".p12", ".pfx"}


def unsupported_stack_requested(prompt: str) -> bool:
    """Return True if the prompt explicitly requests a framework outside Vue+FastAPI."""
    for match in _UNSUPPORTED_STACKS.finditer(prompt):
        prefix = prompt[max(0, match.start() - 24):match.start()]
        if _NEGATION.search(prefix):
            continue
        return True
    return False


def validate_patch_path(path: str) -> str:
    """Reject traversal, absolute paths, credential files, and unauthorized roots."""
    if "\\" in path or "\x00" in path:
        raise ValueError("Patch paths must use normalized relative POSIX paths")
    candidate = PurePosixPath(path)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ValueError("Absolute paths and path traversal are not allowed")
    normalized = candidate.as_posix()
    if normalized not in ALLOWED_ROOT_FILES and not normalized.startswith(ALLOWED_ROOTS):
        raise ValueError("Patch path is outside the authorized application folders")
    if candidate.suffix.lower() in _BLOCKED_SUFFIXES or candidate.name.lower() == ".env":
        raise ValueError("Credential and private-key files are not allowed")
    return normalized


def validate_candidate_paths(paths: list[str]) -> None:
    """Verify all paths are valid and unique after POSIX normalization."""
    normalized = [validate_patch_path(path) for path in paths]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Candidate contains duplicate normalized paths")


def validate_dependency_manifest(path: str, content: str) -> None:
    """Enforce strict npm and Python dependency allowlists."""
    normalized = validate_patch_path(path)
    if normalized == "frontend/package.json":
        manifest = json.loads(content)
        dependencies = set(manifest.get("dependencies", {})) | set(
            manifest.get("devDependencies", {})
        )
        unexpected = dependencies - ALLOWED_NPM_DEPENDENCIES
        if unexpected:
            raise ValueError(
                "Unapproved npm dependencies: " + ", ".join(sorted(unexpected))
            )
    elif normalized == "backend/requirements.txt":
        found: set[str] = set()
        for line in content.splitlines():
            dependency = line.strip()
            if not dependency or dependency.startswith("#"):
                continue
            package = re.split(r"[<=>!~;\[]", dependency, maxsplit=1)[0].strip()
            found.add(re.sub(r"[-_.]+", "-", package).lower())
        unexpected = found - ALLOWED_PYTHON_DEPENDENCIES
        if unexpected:
            raise ValueError(
                "Unapproved Python dependencies: " + ", ".join(sorted(unexpected))
            )


def unsupported_stack_message() -> str:
    return UNSUPPORTED_STACK_MESSAGE
