import type { ComplianceProfile } from "./compliance.js";
import { validateCandidatePaths, validateDependencyManifest } from "./policy.js";
import type { VerificationCheck, VerificationResult } from "./schemas.js";

const REQUIRED_FILES = [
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
];

const PREVIEW_FORBIDDEN_PATTERNS: Array<[RegExp, string]> = [
  [/<script[^>]+src\s*=/i, "external script src"],
  [/<link[^>]+href\s*=\s*['"]?\s*(?:https?:|\/\/)/i, "external stylesheet/link"],
  [/<(?:img|iframe|object|embed|audio|video|source)[^>]+(?:src|data)\s*=\s*['"]?\s*(?:https?:|\/\/)/i, "external media/frame URL"],
  [/\bfetch\s*\(/i, "fetch() network call"],
  [/\bXMLHttpRequest\b/i, "XMLHttpRequest network call"],
  [/\bWebSocket\b/i, "WebSocket network call"],
  [/\bEventSource\b/i, "EventSource network call"],
  [/\bsendBeacon\s*\(/i, "navigator.sendBeacon call"],
  [/http-equiv\s*=\s*['"]?content-security-policy/i, "embedded CSP override"],
];

const STYLE_RE = /<style[^>]*>([\s\S]*?)<\/style>/gi;
const SCRIPT_RE = /<script[^>]*>([\s\S]*?)<\/script>/gi;
const BODY_RE = /<body[^>]*>([\s\S]*?)<\/body>/i;
const INTERACTIVE_RE = /<(?:button|input|select|textarea|form)\b/i;
const EMPTY_APP_SHELL_RE = /<div[^>]+id\s*=\s*["']app["'][^>]*>\s*<\/div>/i;

function checkPreviewSafety(content: string): string[] {
  return PREVIEW_FORBIDDEN_PATTERNS.filter(([re]) => re.test(content)).map(([, label]) => label);
}

function checkPreviewQuality(content: string): string[] {
  const issues: string[] = [];
  let cssLen = 0;
  for (const m of content.matchAll(STYLE_RE)) cssLen += (m[1] ?? "").trim().length;
  let jsLen = 0;
  for (const m of content.matchAll(SCRIPT_RE)) jsLen += (m[1] ?? "").trim().length;
  const bodyMatch = BODY_RE.exec(content);
  const bodyRaw = bodyMatch ? bodyMatch[1] : content;
  const bodyNoScripts = bodyRaw.replace(STYLE_RE, "").replace(SCRIPT_RE, "").trim();

  if (cssLen < 350) {
    issues.push("missing or minimal inline <style> block (needs polished CSS design system)");
  }
  if (jsLen < 350) {
    issues.push("missing or minimal inline <script> block (needs seeded interactive CRUD logic)");
  }
  if (!INTERACTIVE_RE.test(bodyNoScripts)) {
    issues.push("no interactive controls (<button>, <input>, <select>, or <form>) found");
  }
  if (EMPTY_APP_SHELL_RE.test(bodyNoScripts) && bodyNoScripts.replace(/\s+/g, "").length < 160) {
    issues.push('bare empty <div id="app"></div> mount shell instead of complete preview UI');
  }
  if (/>\s*Loading\.\.\.\s*</i.test(bodyNoScripts)) {
    issues.push("static 'Loading...' placeholder detected in preview.html body");
  }
  return issues;
}

/**
 * Lightweight static syntax sanity check for Python source files in Node.js.
 * Checks balanced delimiters and unclosed string literals without executing code.
 */
function checkPythonSyntaxStatic(filePath: string, content: string): string | null {
  const stack: Array<{ ch: string; line: number }> = [];
  const pairs: Record<string, string> = { ")": "(", "]": "[", "}": "{" };
  let line = 1;
  let i = 0;

  while (i < content.length) {
    const ch = content[i];
    if (ch === "\n") {
      line += 1;
      i += 1;
      continue;
    }
    if (ch === "#") {
      while (i < content.length && content[i] !== "\n") i += 1;
      continue;
    }
    if (ch === '"' || ch === "'") {
      const triple = content.slice(i, i + 3);
      if (triple === '"""' || triple === "'''") {
        i += 3;
        const closeIdx = content.indexOf(triple, i);
        if (closeIdx === -1) {
          return `${filePath}:${line}: unterminated triple-quoted string`;
        }
        for (let k = i; k < closeIdx; k++) {
          if (content[k] === "\n") line += 1;
        }
        i = closeIdx + 3;
        continue;
      }
      const quote = ch;
      i += 1;
      let closed = false;
      while (i < content.length) {
        if (content[i] === "\\") {
          i += 2;
          continue;
        }
        if (content[i] === quote) {
          closed = true;
          i += 1;
          break;
        }
        if (content[i] === "\n") {
          return `${filePath}:${line}: unterminated string literal`;
        }
        i += 1;
      }
      if (!closed) {
        return `${filePath}:${line}: unterminated string literal`;
      }
      continue;
    }
    if (ch === "(" || ch === "[" || ch === "{") {
      stack.push({ ch, line });
    } else if (ch === ")" || ch === "]" || ch === "}") {
      const top = stack.pop();
      if (!top || top.ch !== pairs[ch]) {
        return `${filePath}:${line}: unmatched '${ch}'`;
      }
    }
    i += 1;
  }

  if (stack.length > 0) {
    const unclosed = stack[stack.length - 1];
    return `${filePath}:${unclosed.line}: unclosed '${unclosed.ch}'`;
  }
  return null;
}

function checkAccessibility(previewHtml: string): string[] {
  const issues: string[] = [];
  if (!/<html[^>]*\blang\s*=\s*['"]?[a-z]{2}/i.test(previewHtml)) {
    issues.push("missing <html lang='en'>");
  }
  if (!/skip\s+to\s+(?:main\s+)?content|href\s*=\s*['"]#main/i.test(previewHtml)) {
    issues.push("missing skip-to-main-content link");
  }
  for (const tag of ["header", "main", "footer"]) {
    if (!new RegExp(`<${tag}\\b`, "i").test(previewHtml)) {
      issues.push(`missing semantic <${tag}> landmark`);
    }
  }
  if (!/<label\b/i.test(previewHtml)) {
    issues.push("missing explicit <label> elements");
  }
  if (!/aria-live\s*=/i.test(previewHtml)) {
    issues.push("missing aria-live announcement region");
  }
  if (!/role\s*=\s*['"]dialog['"]|aria-modal\s*=\s*['"]true['"]/i.test(previewHtml)) {
    issues.push("missing role='dialog' / aria-modal='true' on modal");
  }
  if (!previewHtml.includes(":focus-visible")) {
    issues.push("missing :focus-visible keyboard focus styles");
  }
  if (!previewHtml.includes("prefers-reduced-motion")) {
    issues.push("missing prefers-reduced-motion CSS rule");
  }
  return issues;
}

function checkPrivacyCompliance(previewHtml: string, region: string): string[] {
  const lower = previewHtml.toLowerCase();
  const issues: string[] = [];
  if (region === "india" || region === "both") {
    if (!lower.includes("privacy notice")) issues.push("DPDP: missing Privacy Notice");
    if (!lower.includes("data protection board") && !lower.includes("dpbi")) {
      issues.push("DPDP: missing Data Protection Board of India complaint path");
    }
    const checkboxTags =
      previewHtml.match(/<input[^>]+type\s*=\s*['"]?checkbox['"]?[^>]*>/gi) ?? [];
    if (checkboxTags.length === 0) {
      issues.push("DPDP: missing affirmative consent checkbox");
    } else if (
      checkboxTags.some((tag) => /consent/i.test(tag) && /\bchecked\b/i.test(tag))
    ) {
      issues.push("DPDP: consent checkbox must NOT be pre-ticked");
    }
    if (!lower.includes("withdraw")) issues.push("DPDP: missing easy Withdraw Consent control");
    if (!lower.includes("grievance")) issues.push("DPDP: missing Grievance Officer contact/redressal");
    if (!/\b(?:erase|erasure|delete|nominee)\b/.test(lower)) {
      issues.push("DPDP: missing Data Principal rights (erasure/correction/nominee)");
    }
  }
  if (region === "europe" || region === "both") {
    if (!lower.includes("accept all") || !lower.includes("reject all")) {
      issues.push("GDPR: missing equal-weight 'Accept All' and 'Reject All' cookie banner controls");
    }
    if (!/manage\s+preferences|cookie\s+settings|manage\s+consent/.test(lower)) {
      issues.push("GDPR: missing persistent 'Manage Preferences' / 'Cookie Settings' control");
    }
    if (!lower.includes("privacy notice") && !lower.includes("privacy policy")) {
      issues.push("GDPR: missing Privacy Notice");
    }
    if (!lower.includes("lawful basis") || !lower.includes("retention")) {
      issues.push("GDPR: missing lawful basis or retention period disclosure");
    }
    if (!lower.includes("dpo") && !lower.includes("data protection officer")) {
      issues.push("GDPR: missing DPO contact");
    }
    if (
      !lower.includes("export") ||
      !/\b(?:erase|erasure|forget|forgotten|delete)\b/.test(lower)
    ) {
      issues.push("GDPR: missing Data Subject export/erasure controls");
    }
  }
  return issues;
}

export function verifyCandidate(
  files: Array<{ path: string; content: string }>,
  acceptanceChecks: string[],
  complianceProfile?: ComplianceProfile | null
): VerificationResult {
  const byPath = new Map<string, string>();
  for (const item of files) {
    byPath.set(item.path, item.content);
  }
  const checks: VerificationCheck[] = [];
  const record = (name: string, passed: boolean, detail: string) => {
    checks.push({ name, passed, detail });
  };

  try {
    validateCandidatePaths([...byPath.keys()]);
    record("authorized_paths", true, "All candidate paths are within approved roots.");
  } catch (err) {
    record("authorized_paths", false, err instanceof Error ? err.message : String(err));
  }

  const missing = REQUIRED_FILES.filter((req) => !byPath.has(req)).sort();
  record(
    "required_files",
    missing.length === 0,
    missing.length === 0
      ? "All required starter files are present."
      : `Missing required files: ${missing.join(", ")}`
  );

  for (const manifestPath of ["frontend/package.json", "backend/requirements.txt"]) {
    const content = byPath.get(manifestPath);
    if (content === undefined) continue;
    try {
      validateDependencyManifest(manifestPath, content);
      record(`dependencies:${manifestPath}`, true, "Manifest uses approved dependencies and safe scripts.");
    } catch (err) {
      record(
        `dependencies:${manifestPath}`,
        false,
        err instanceof Error ? err.message : String(err)
      );
    }
  }

  const previewHtml = byPath.get("frontend/preview.html");
  if (previewHtml !== undefined) {
    const issues = checkPreviewSafety(previewHtml);
    record(
      "preview_safety",
      issues.length === 0,
      issues.length === 0
        ? "preview.html is self-contained with no external scripts or network calls."
        : `Unsafe preview.html constructs detected: ${issues.join(", ")}`
    );
    const qualityIssues = checkPreviewQuality(previewHtml);
    record(
      "preview_quality",
      qualityIssues.length === 0,
      qualityIssues.length === 0
        ? "preview.html includes inline styling, interactive controls, and seeded client logic."
        : `Incomplete preview.html UI detected: ${qualityIssues.join("; ")}`
    );
    const a11yIssues = checkAccessibility(previewHtml);
    record(
      "accessibility_wcag_aa",
      a11yIssues.length === 0,
      a11yIssues.length === 0
        ? "preview.html meets core WCAG 2.1 AA static checks (lang, skip link, landmarks, labels, dialog, focus, reduced motion)."
        : `WCAG 2.1 AA gaps detected: ${a11yIssues.join("; ")}`
    );
    const region = complianceProfile?.region ?? "global";
    if (region === "india" || region === "europe" || region === "both") {
      const privacyIssues = checkPrivacyCompliance(previewHtml, region);
      record(
        `privacy_compliance:${region}`,
        privacyIssues.length === 0,
        privacyIssues.length === 0
          ? `preview.html includes required ${region.toUpperCase()} privacy notice, consent, withdrawal, and rights controls.`
          : `Missing ${region.toUpperCase()} compliance controls: ${privacyIssues.join("; ")}`
      );
    } else {
      record(
        "privacy_compliance:global",
        true,
        "Global mode selected (WCAG 2.1 AA active; choose India or Europe to enforce DPDP/GDPR controls)."
      );
    }
  }

  const syntaxErrors: string[] = [];
  for (const [filePath, content] of byPath.entries()) {
    if (!filePath.endsWith(".py")) continue;
    const err = checkPythonSyntaxStatic(filePath, content);
    if (err) syntaxErrors.push(err);
  }
  record(
    "python_syntax",
    syntaxErrors.length === 0,
    syntaxErrors.length === 0
      ? "Python files pass static delimiter and literal checks."
      : `Python syntax errors: ${syntaxErrors.join("; ")}`
  );

  const frontend = byPath.get("frontend/package.json") ?? "";
  let hasVue = false;
  if (frontend) {
    try {
      const pkg = JSON.parse(frontend) as {
        dependencies?: Record<string, unknown>;
        devDependencies?: Record<string, unknown>;
      };
      const deps = { ...(pkg.dependencies ?? {}), ...(pkg.devDependencies ?? {}) };
      hasVue = "vue" in deps;
    } catch {
      hasVue = false;
    }
  }
  record(
    "vue_target",
    hasVue,
    hasVue ? "Vue.js is declared." : "frontend/package.json must declare vue."
  );

  const passed = checks.every((c) => c.passed);
  return {
    profile: "static_only",
    passed,
    checks,
    acceptance_checks: acceptanceChecks,
    runtime_build: "not_run",
    database_persistence: "not_run",
    warning:
      "This service does not execute generated code. A disposable isolated build and " +
      "database verification service is required before claiming a working build or export.",
  };
}
