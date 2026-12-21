from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

from app.schemas import UNSUPPORTED_STACK_MESSAGE

# Match explicit framework requests while avoiding ordinary English words
# such as "next page", "express interest", "node graph editor", or "Phoenix hotel".
_UNSUPPORTED_STACKS = re.compile(
    r"\b("
    r"react(?:\.js|js)?|next\.js|nextjs|express\.js|expressjs|node\.js|nodejs|"
    r"django|flask|angular|svelte(?:kit)?|ruby\s+on\s+rails|spring\s+boot|"
    r"asp\.net|laravel|nest(?:\.js|js)?|"
    r"(?:use|using|with|in|build\s+with|backend\s+in|powered\s+by)\s+(?:next|express|node|rails|spring|phoenix)\b"
    r")",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:not|avoid|without|instead of|rather than|excluding)\s*$", re.I)

ALLOWED_ROOTS = ("frontend/", "backend/", "tests/")
ALLOWED_ROOT_FILES = {"README.md"}
ALLOWED_NPM_DEPENDENCIES = {
    "vue",
    "vue-router",
    "vite",
    "@vitejs/plugin-vue",
    "typescript",
    "vue-tsc",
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
_BLOCKED_SUFFIXES = {".env", ".pem", ".key", ".p12", ".pfx", ".crt", ".npmrc", ".pypirc", ".netrc"}
_BLOCKED_FILENAMES = {".npmrc", ".pypirc", ".netrc", ".git-credentials", "id_rsa", "id_ed25519"}
_BLOCKED_NPM_SCRIPT_NAMES = {
    "preinstall",
    "install",
    "postinstall",
    "preuninstall",
    "postuninstall",
    "prepare",
    "prepublish",
    "prepublishonly",
    "postpublish",
    "prepack",
    "postpack",
    "prestart",
    "poststart",
    "prebuild",
    "postbuild",
    "predev",
    "postdev",
}
_UNSAFE_SCRIPT_RE = re.compile(
    r"(?:&&|\|\||[;|`]|\$\(|curl\b|wget\b|powershell\b|cmd\s+/c|\b(?:sh|bash|zsh)\s+-c|\beval\b|\bnode\s+-e)",
    re.IGNORECASE,
)
_ALLOWED_VITE_SCRIPT_RE = re.compile(
    r"^(?:vite(?:\s+(?:build|preview|--host(?:\s+\S+)?|--port(?:\s+\d+)?))*|vue-tsc(?:\s+--noEmit)?)$"
)
_UNSAFE_NPM_VERSION_RE = re.compile(
    r"^(?:git\+|https?://|file:|link:|github:|gitlab:|bitbucket:|ssh://|workspace:)",
    re.IGNORECASE,
)
_PIP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9_,.-]+\])?(?:[<>!=~]{1,2}[A-Za-z0-9.*+_!-]+(?:,[<>!=~]{1,2}[A-Za-z0-9.*+_!-]+)*)?$")


def unsupported_stack_requested(prompt: str) -> bool:
    """Return True if the prompt explicitly requests a framework outside Vue+FastAPI."""
    for match in _UNSUPPORTED_STACKS.finditer(prompt):
        prefix = prompt[max(0, match.start() - 24):match.start()]
        if _NEGATION.search(prefix):
            continue
        return True
    return False


def validate_patch_path(path: str) -> str:
    """Reject traversal, absolute paths, credential/config files, and unauthorized roots."""
    if "\\" in path or "\x00" in path:
        raise ValueError("Patch paths must use normalized relative POSIX paths")
    candidate = PurePosixPath(path)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ValueError("Absolute paths and path traversal are not allowed")
    normalized = candidate.as_posix()
    if normalized not in ALLOWED_ROOT_FILES and not normalized.startswith(ALLOWED_ROOTS):
        raise ValueError("Patch path is outside the authorized application folders")
    name_lower = candidate.name.lower()
    if (
        name_lower == ".env"
        or name_lower.startswith(".env.")
        or name_lower in _BLOCKED_FILENAMES
        or candidate.suffix.lower() in _BLOCKED_SUFFIXES
    ):
        raise ValueError("Credential, environment, registry config, and private-key files are not allowed")
    return normalized


def validate_candidate_paths(paths: list[str]) -> None:
    """Verify all paths are valid and unique after POSIX normalization."""
    normalized = [validate_patch_path(path) for path in paths]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Candidate contains duplicate normalized paths")


def validate_dependency_manifest(path: str, content: str) -> None:
    """Enforce strict npm/Python dependency allowlists, safe scripts, and no pip CLI flags."""
    normalized = validate_patch_path(path)
    if normalized == "frontend/package.json":
        try:
            manifest = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"frontend/package.json is empty or invalid JSON ({exc.msg} at line {exc.lineno})"
            ) from exc
        if not isinstance(manifest, dict):
            raise ValueError("frontend/package.json must contain a JSON object")

        all_deps: dict[str, str] = {}
        for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
            entries = manifest.get(section)
            if entries is None:
                continue
            if not isinstance(entries, dict):
                raise ValueError(f"frontend/package.json {section} must be an object")
            for pkg_name, spec in entries.items():
                all_deps[str(pkg_name)] = str(spec).strip()

        unexpected = set(all_deps) - ALLOWED_NPM_DEPENDENCIES
        if unexpected:
            raise ValueError(
                "Unapproved npm dependencies: " + ", ".join(sorted(unexpected))
            )
        for pkg_name, spec in all_deps.items():
            if not spec or _UNSAFE_NPM_VERSION_RE.match(spec) or "://" in spec:
                raise ValueError(f"Unsafe npm version specifier for {pkg_name}: {spec}")

        scripts = manifest.get("scripts")
        if scripts is not None:
            if not isinstance(scripts, dict):
                raise ValueError("frontend/package.json scripts must be an object")
            for script_name, command in scripts.items():
                sname = str(script_name).strip().lower()
                cmd = str(command).strip()
                if sname in _BLOCKED_NPM_SCRIPT_NAMES:
                    raise ValueError(f"Blocked npm lifecycle script: {script_name}")
                if _UNSAFE_SCRIPT_RE.search(cmd) or not _ALLOWED_VITE_SCRIPT_RE.match(cmd):
                    raise ValueError(
                        f"Unsafe or non-Vite npm script '{script_name}': {cmd}"
                    )

    elif normalized == "backend/requirements.txt":
        found: set[str] = set()
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("-") or "://" in line or " --" in line or "\t--" in line or "@" in line:
                raise ValueError(f"Disallowed pip option or URL in requirements.txt: {line}")
            compact = re.sub(r"\s+", "", line)
            if not _PIP_NAME_RE.match(compact):
                raise ValueError(f"Invalid requirement specifier in requirements.txt: {line}")
            package = re.split(r"[<=>!~;\[]", compact, maxsplit=1)[0].strip()
            found.add(re.sub(r"[-_.]+", "-", package).lower())
        unexpected = found - ALLOWED_PYTHON_DEPENDENCIES
        if unexpected:
            raise ValueError(
                "Unapproved Python dependencies: " + ", ".join(sorted(unexpected))
            )


def unsupported_stack_message() -> str:
    return UNSUPPORTED_STACK_MESSAGE
