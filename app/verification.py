from __future__ import annotations

import ast
import json
import re
from typing import Any

from app.policy import validate_candidate_paths, validate_dependency_manifest

REQUIRED_FILES = {
    "frontend/package.json",
    "frontend/index.html",
    "frontend/src/App.vue",
    "backend/requirements.txt",
    "backend/app/main.py",
    "backend/app/schemas.py",
    "backend/migrations/README.md",
    "backend/seed.py",
    "backend/tests/test_api.py",
}

REQUIRED_ALTERNATIVES: list[tuple[str, tuple[str, ...]]] = [
    ("frontend/vite.config.(js|ts)", ("frontend/vite.config.js", "frontend/vite.config.ts")),
    ("frontend/src/main.(js|ts)", ("frontend/src/main.js", "frontend/src/main.ts")),
]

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


def _check_accessibility(preview_html: str) -> list[str]:
    lower = preview_html.lower()
    issues: list[str] = []
    if not re.search(r"<html[^>]*\blang\s*=\s*['\"]?[a-z]{2}", preview_html, re.IGNORECASE):
        issues.append("missing <html lang='en'>")
    if not re.search(r"skip\s+to\s+(?:main\s+)?content|href\s*=\s*['\"]#main", preview_html, re.IGNORECASE):
        issues.append("missing skip-to-main-content link")
    for tag in ("header", "main", "footer"):
        if not re.search(rf"<{tag}\b", preview_html, re.IGNORECASE):
            issues.append(f"missing semantic <{tag}> landmark")
    if not re.search(r"<label\b", preview_html, re.IGNORECASE):
        issues.append("missing explicit <label> elements")
    if not re.search(r"aria-live\s*=", preview_html, re.IGNORECASE):
        issues.append("missing aria-live announcement region")
    if not re.search(r"role\s*=\s*['\"]dialog['\"]|aria-modal\s*=\s*['\"]true['\"]", preview_html, re.IGNORECASE):
        issues.append("missing role='dialog' / aria-modal='true' on modal")
    if ":focus-visible" not in preview_html:
        issues.append("missing :focus-visible keyboard focus styles")
    if "prefers-reduced-motion" not in preview_html:
        issues.append("missing prefers-reduced-motion CSS rule")
    if "accessibility" not in lower:
        issues.append("missing visible 'Accessibility' button/panel control in UI")
    if not re.search(r"high[\s-]*contrast|data-contrast", lower):
        issues.append("missing interactive High Contrast mode toggle")
    if not re.search(r"text[\s-]*size|font[\s-]*size|fontscale|a\+", lower):
        issues.append("missing interactive Text Size (A-/A/A+) control")
    if not re.search(r"\bescape\b", lower):
        issues.append("missing Escape key handler to close accessible dialogs")
    return issues


def _check_privacy_compliance(preview_html: str, region: str) -> list[str]:
    lower = preview_html.lower()
    issues: list[str] = []
    if region in {"india", "both"}:
        if "privacy notice" not in lower:
            issues.append("DPDP: missing Privacy Notice")
        if "data protection board" not in lower and "dpbi" not in lower:
            issues.append("DPDP: missing Data Protection Board of India complaint path")
        checkbox_tags = re.findall(r"<input[^>]+type\s*=\s*['\"]?checkbox['\"]?[^>]*>", preview_html, re.IGNORECASE)
        if not checkbox_tags:
            issues.append("DPDP: missing affirmative consent checkbox")
        elif any(re.search(r"\bchecked\b", tag, re.IGNORECASE) for tag in checkbox_tags if "consent" in tag.lower()):
            issues.append("DPDP: consent checkbox must NOT be pre-ticked")
        if "withdraw" not in lower:
            issues.append("DPDP: missing easy Withdraw Consent control")
        if "grievance" not in lower:
            issues.append("DPDP: missing Grievance Officer contact/redressal")
        if not re.search(r"\b(?:erase|erasure|delete|nominee)\b", lower):
            issues.append("DPDP: missing Data Principal rights (erasure/correction/nominee)")
    if region in {"europe", "both"}:
        if "accept all" not in lower or "reject all" not in lower:
            issues.append("GDPR: missing equal-weight 'Accept All' and 'Reject All' cookie banner controls")
        if not re.search(r"manage\s+preferences|cookie\s+settings|manage\s+consent", lower):
            issues.append("GDPR: missing persistent 'Manage Preferences' / 'Cookie Settings' control")
        if "privacy notice" not in lower and "privacy policy" not in lower:
            issues.append("GDPR: missing Privacy Notice")
        if "lawful basis" not in lower or "retention" not in lower:
            issues.append("GDPR: missing lawful basis or retention period disclosure")
        if "dpo" not in lower and "data protection officer" not in lower:
            issues.append("GDPR: missing DPO contact")
        if "export" not in lower or not re.search(r"\b(?:erase|erasure|forget|forgotten|delete)\b", lower):
            issues.append("GDPR: missing Data Subject export/erasure controls")
    return issues


def _check_vue_sfc_syntax(by_path: dict[str, str]) -> list[str]:
    issues: list[str] = []
    for path, content in by_path.items():
        if not path.endswith(".vue"):
            continue
        open_tpl = len(re.findall(r"<template\b", content, re.IGNORECASE))
        close_tpl = len(re.findall(r"</template\s*>", content, re.IGNORECASE))
        if open_tpl == 0 or open_tpl != close_tpl:
            issues.append(f"{path}: unbalanced <template> tags ({open_tpl} open / {close_tpl} close)")
        open_script = len(re.findall(r"<script\b", content, re.IGNORECASE))
        close_script = len(re.findall(r"</script\s*>", content, re.IGNORECASE))
        if open_script != close_script:
            issues.append(f"{path}: unbalanced <script> tags ({open_script} open / {close_script} close)")
        open_style = len(re.findall(r"<style\b", content, re.IGNORECASE))
        close_style = len(re.findall(r"</style\s*>", content, re.IGNORECASE))
        if open_style != close_style:
            issues.append(f"{path}: unbalanced <style> tags ({open_style} open / {close_style} close)")
    return issues


def _check_fastapi_contract(by_path: dict[str, str]) -> list[str]:
    issues: list[str] = []
    main_py = by_path.get("backend/app/main.py", "")
    if not main_py:
        return issues
    if "CORSMiddleware" not in main_py:
        issues.append("backend/app/main.py: missing CORSMiddleware configuration")
    if not re.search(r"@(?:app|router)\.(?:get|post|put|patch|delete)\(", main_py):
        issues.append("backend/app/main.py: no FastAPI route decorators found")
    if not re.search(r"""["']/health["']""", main_py):
        issues.append("backend/app/main.py: missing GET /health endpoint")
    schemas_py = by_path.get("backend/app/schemas.py", "")
    if schemas_py and ("orm_mode" in schemas_py or "class Config:" in schemas_py):
        issues.append("backend/app/schemas.py: use Pydantic v2 ConfigDict(from_attributes=True) instead of orm_mode/class Config")
    return issues


def _check_python_runtime_safety(by_path: dict[str, str]) -> list[str]:
    """Catch common runtime import/NameError crashes and unsafe eval/exec before preview starts."""
    issues: list[str] = []
    candidate_paths = set(by_path.keys())
    for path, content in by_path.items():
        if not path.startswith("backend/") or not path.endswith(".py") or path.startswith("backend/tests/"):
            continue
        try:
            tree = ast.parse(content, filename=path)
        except SyntaxError:
            continue

        imported_names: set[str] = set()
        defined_names: set[str] = set()
        used_root_names: set[str] = set()
        attr_roots: set[str] = set()
        bad_calls: list[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_names.add((alias.asname or alias.name.split(".")[0]))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                # Check for imports of backend.app.* which break when running from cwd=backend/
                if mod.startswith("backend.app"):
                    issues.append(
                        f"{path}:{node.lineno}: use 'from app...' instead of 'from {mod}...' so uvicorn runs cleanly from backend/"
                    )
                elif mod.startswith("app."):
                    rel_mod = mod.replace(".", "/")
                    if (
                        f"backend/{rel_mod}.py" not in candidate_paths
                        and f"backend/{rel_mod}/__init__.py" not in candidate_paths
                    ):
                        issues.append(
                            f"{path}:{node.lineno}: imports missing local module '{mod}' (file not in project)"
                        )
                for alias in node.names:
                    imported_names.add(alias.asname or alias.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defined_names.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        defined_names.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                defined_names.add(node.target.id)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                attr_roots.add(node.value.id)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used_root_names.add(node.id)
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                    bad_calls.append(f"{node.func.id}() at line {node.lineno}")

        if "os" in attr_roots and "os" not in imported_names:
            issues.append(f"{path}: uses 'os.' without 'import os'")

        if bad_calls:
            issues.append(
                f"{path}: unsafe dynamic code execution forbidden ({', '.join(bad_calls)}) — use safe ast.parse arithmetic evaluation instead"
            )

        if path == "backend/app/main.py":
            if re.search(r"Depends\s*\(\s*get_db\s*\)", content) and "get_db" not in (defined_names | imported_names):
                issues.append(f"{path}: uses Depends(get_db) but 'get_db' is neither defined nor imported")
            # Catch response_model=<Name> referencing an undefined/unimported schema
            for match in re.finditer(r"response_model\s*=\s*(?:list\s*\[\s*)?([A-Z][A-Za-z0-9_]*)", content):
                schema_name = match.group(1)
                if schema_name not in (defined_names | imported_names):
                    issues.append(
                        f"{path}: response_model={schema_name} is not defined or imported from app.schemas"
                    )
            if "check_same_thread" in content and "startswith" not in content and "sqlite" in content.lower():
                if not re.search(r"if\s+[^:\n]*sqlite", content, re.IGNORECASE):
                    issues.append(
                        f"{path}: pass connect_args={{'check_same_thread': False}} only when DATABASE_URL starts with 'sqlite'"
                    )

        _ = used_root_names  # reserved for future checks
    return issues


def _check_frontend_secret_safety(by_path: dict[str, str]) -> list[str]:
    issues: list[str] = []
    secret_re = re.compile(
        r"(?:GEMINI_API_KEY|OLLAMA_API_KEY|generativelanguage\.googleapis\.com|AIza[0-9A-Za-z_-]{20,})",
    )
    for path, content in by_path.items():
        if not path.startswith("frontend/"):
            continue
        if secret_re.search(content):
            issues.append(f"{path}: must not reference API keys or Gemini endpoint URLs in frontend code")
    return issues


def verify_candidate(
    files: list[dict[str, Any]],
    acceptance_checks: list[str],
    compliance_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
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
    for label, options in REQUIRED_ALTERNATIVES:
        if not any(opt in by_path for opt in options):
            missing.append(label)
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
        preview_html = by_path["frontend/preview.html"]
        preview_issues = _check_preview_safety(preview_html)
        record(
            "preview_safety",
            not preview_issues,
            "preview.html is self-contained with no external scripts or network calls."
            if not preview_issues
            else "Unsafe preview.html constructs detected: " + ", ".join(preview_issues),
        )
        quality_issues = _check_preview_quality(preview_html)
        record(
            "preview_quality",
            not quality_issues,
            "preview.html includes inline styling, interactive controls, and seeded client logic."
            if not quality_issues
            else "Incomplete preview.html UI detected: " + "; ".join(quality_issues),
        )
        a11y_issues = _check_accessibility(preview_html)
        record(
            "accessibility_wcag_aa",
            not a11y_issues,
            "preview.html meets core WCAG 2.1 AA static checks (lang, skip link, landmarks, labels, dialog, focus, reduced motion)."
            if not a11y_issues
            else "WCAG 2.1 AA gaps detected: " + "; ".join(a11y_issues),
        )
        region = str((compliance_profile or {}).get("region") or "global")
        if region in {"india", "europe", "both"}:
            privacy_issues = _check_privacy_compliance(preview_html, region)
            record(
                f"privacy_compliance:{region}",
                not privacy_issues,
                f"preview.html includes required {region.upper()} privacy notice, consent, withdrawal, and rights controls."
                if not privacy_issues
                else f"Missing {region.upper()} compliance controls: " + "; ".join(privacy_issues),
            )
        else:
            record(
                "privacy_compliance:global",
                True,
                "Global mode selected (WCAG 2.1 AA active; choose India or Europe to enforce DPDP/GDPR controls).",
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

    vue_issues = _check_vue_sfc_syntax(by_path)
    record(
        "vue_sfc_syntax",
        not vue_issues,
        "Vue single-file components have balanced template, script, and style tags."
        if not vue_issues
        else "Vue SFC tag errors: " + "; ".join(vue_issues),
    )

    fastapi_issues = _check_fastapi_contract(by_path)
    record(
        "fastapi_contract",
        not fastapi_issues,
        "FastAPI entrypoint includes CORSMiddleware, routes, /health, and Pydantic v2 schemas."
        if not fastapi_issues
        else "FastAPI contract issues: " + "; ".join(fastapi_issues),
    )

    py_runtime_issues = _check_python_runtime_safety(by_path)
    record(
        "python_runtime_safety",
        not py_runtime_issues,
        "Backend Python imports, dependencies, DB config, and call safety checks passed."
        if not py_runtime_issues
        else "Backend Python runtime/security issues: " + "; ".join(py_runtime_issues),
    )

    secret_issues = _check_frontend_secret_safety(by_path)
    record(
        "frontend_secret_safety",
        not secret_issues,
        "Frontend code contains no API keys or internal Gemini endpoint URLs."
        if not secret_issues
        else "Frontend secret exposure: " + "; ".join(secret_issues),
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
