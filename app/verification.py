from __future__ import annotations

import ast
import json
import re
from typing import Any

from app.policy import validate_candidate_paths, validate_dependency_manifest

REQUIRED_FILES = {
    "frontend/package.json",
    "frontend/index.html",
    "frontend/vite.config.js",
    "frontend/src/main.js",
    "frontend/src/App.vue",
    "backend/requirements.txt",
    "backend/app/main.py",
    "backend/app/schemas.py",
    "backend/migrations/README.md",
    "backend/seed.py",
    "backend/tests/test_api.py",
}

_PREVIEW_FORBIDDEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"<script[^>]+src\s*=", re.IGNORECASE), "external script src"),
    (re.compile(r"<link[^>]+href\s*=\s*['\"]?\s*(?:https?:|//)", re.IGNORECASE), "external stylesheet/link"),
    (re.compile(r"<(?:img|iframe|object|embed|audio|video|source)[^>]+(?:src|data)\s*=\s*['\"]?\s*(?:https?:|//)", re.IGNORECASE), "external media/frame URL"),
    (re.compile(r"\bfetch\s*\(", re.IGNORECASE), "fetch() network call"),
    (re.compile(r"\bXMLHttpRequest\b", re.IGNORECASE), "XMLHttpRequest network call"),
    (re.compile(r"\bWebSocket\b", re.IGNORECASE), "WebSocket network call"),
    (re.compile(r"\bEventSource\b", re.IGNORECASE), "EventSource network call"),
    (re.compile(r"\bsendBeacon\s*\(", re.IGNORECASE), "navigator.sendBeacon call"),
    (re.compile(r"http-equiv\s*=\s*['\"]?content-security-policy", re.IGNORECASE), "embedded CSP override"),
]


_STYLE_RE = re.compile(r"<style[^>]*>([\s\S]*?)</style>", re.IGNORECASE)
_SCRIPT_RE = re.compile(r"<script[^>]*>([\s\S]*?)</script>", re.IGNORECASE)
_BODY_RE = re.compile(r"<body[^>]*>([\s\S]*?)</body>", re.IGNORECASE)
_INTERACTIVE_RE = re.compile(r"<(?:button|input|select|textarea|form)\b", re.IGNORECASE)
_EMPTY_APP_SHELL_RE = re.compile(r'<div[^>]+id\s*=\s*["\']app["\'][^>]*>\s*</div>', re.IGNORECASE)


def _check_preview_safety(content: str) -> list[str]:
    findings: list[str] = []
    for pattern, label in _PREVIEW_FORBIDDEN_PATTERNS:
        if pattern.search(content):
            findings.append(label)
    return findings


def _check_preview_quality(content: str) -> list[str]:
    issues: list[str] = []
    css_len = sum(len(match.group(1).strip()) for match in _STYLE_RE.finditer(content))
    js_len = sum(len(match.group(1).strip()) for match in _SCRIPT_RE.finditer(content))
    body_match = _BODY_RE.search(content)
    body_raw = body_match.group(1) if body_match else content
    body_no_scripts = _SCRIPT_RE.sub("", _STYLE_RE.sub("", body_raw)).strip()

    if css_len < 350:
        issues.append("missing or minimal inline <style> block (needs polished CSS design system)")
    if js_len < 350:
        issues.append("missing or minimal inline <script> block (needs seeded interactive CRUD logic)")
    if not _INTERACTIVE_RE.search(body_no_scripts):
        issues.append("no interactive controls (<button>, <input>, <select>, or <form>) found")
    if _EMPTY_APP_SHELL_RE.search(body_no_scripts) and len(re.sub(r"\s+", "", body_no_scripts)) < 160:
        issues.append("bare empty <div id=\"app\"></div> mount shell instead of complete preview UI")
    if re.search(r">\s*Loading\.\.\.\s*<", body_no_scripts, re.IGNORECASE):
        issues.append("static 'Loading...' placeholder detected in preview.html body")
    return issues


def verify_candidate(files: list[dict[str, Any]], acceptance_checks: list[str]) -> dict[str, Any]:
    """Perform static-only verification without executing untrusted generated code."""
    by_path = {item["path"]: item["content"] for item in files}
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})

    try:
        validate_candidate_paths(list(by_path))
        record("authorized_paths", True, "All candidate paths are within approved roots.")
    except ValueError as exc:
        record("authorized_paths", False, str(exc))

    missing = sorted(REQUIRED_FILES - set(by_path))
    record(
        "required_files",
        not missing,
        "All required starter files are present."
        if not missing
        else "Missing required files: " + ", ".join(missing),
    )

    for manifest_path in ("frontend/package.json", "backend/requirements.txt"):
        if manifest_path not in by_path:
            continue
        try:
            validate_dependency_manifest(manifest_path, by_path[manifest_path])
            record(f"dependencies:{manifest_path}", True, "Manifest uses approved dependencies and safe scripts.")
        except (ValueError, json.JSONDecodeError) as exc:
            record(f"dependencies:{manifest_path}", False, str(exc))

    if "frontend/preview.html" in by_path:
        preview_issues = _check_preview_safety(by_path["frontend/preview.html"])
        record(
            "preview_safety",
            not preview_issues,
            "preview.html is self-contained with no external scripts or network calls."
            if not preview_issues
            else "Unsafe preview.html constructs detected: " + ", ".join(preview_issues),
        )
        quality_issues = _check_preview_quality(by_path["frontend/preview.html"])
        record(
            "preview_quality",
            not quality_issues,
            "preview.html includes inline styling, interactive controls, and seeded client logic."
            if not quality_issues
            else "Incomplete preview.html UI detected: " + "; ".join(quality_issues),
        )

    syntax_errors = []
    for path, content in by_path.items():
        if not path.endswith(".py"):
            continue
        try:
            ast.parse(content, filename=path)
        except SyntaxError as exc:
            syntax_errors.append(f"{path}:{exc.lineno}: {exc.msg}")
    record(
        "python_syntax",
        not syntax_errors,
        "Python files parse successfully with ast.parse."
        if not syntax_errors
        else "Python syntax errors: " + "; ".join(syntax_errors),
    )

    frontend = by_path.get("frontend/package.json", "")
    try:
        package = json.loads(frontend) if frontend else {}
        dependencies = {
            **package.get("dependencies", {}),
            **package.get("devDependencies", {}),
        }
        has_vue = "vue" in dependencies
    except json.JSONDecodeError:
        has_vue = False
    record(
        "vue_target",
        has_vue,
        "Vue.js is declared."
        if has_vue
        else "frontend/package.json must declare vue.",
    )

    passed = all(check["passed"] for check in checks)
    return {
        "profile": "static_only",
        "passed": passed,
        "checks": checks,
        "acceptance_checks": acceptance_checks,
        "runtime_build": "not_run",
        "database_persistence": "not_run",
        "warning": (
            "This service does not execute generated code. A disposable isolated build and "
            "database verification service is required before claiming a working build or export."
        ),
    }
