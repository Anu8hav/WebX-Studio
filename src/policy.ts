import path from "node:path";
import { UNSUPPORTED_STACK_MESSAGE } from "./schemas.js";

// Match explicit framework requests while avoiding ordinary English words
// such as "next page", "express interest", "node graph editor", or "Phoenix hotel".
const UNSUPPORTED_STACKS =
  /\b(react(?:\.js|js)?|next\.js|nextjs|express\.js|expressjs|node\.js|nodejs|django|flask|angular|svelte(?:kit)?|ruby\s+on\s+rails|spring\s+boot|asp\.net|laravel|nest(?:\.js|js)?|(?:use|using|with|in|build\s+with|backend\s+in|powered\s+by)\s+(?:next|express|node|rails|spring|phoenix)\b)/gi;

const NEGATION = /\b(?:not|avoid|without|instead of|rather than|excluding)\s*$/i;
const ALLOWED_ROOTS = ["frontend/", "backend/", "tests/"];
const ALLOWED_ROOT_FILES = new Set(["README.md"]);
const ALLOWED_NPM_DEPENDENCIES = new Set(["vue", "vite", "@vitejs/plugin-vue"]);
const ALLOWED_PYTHON_DEPENDENCIES = new Set([
  "fastapi",
  "python-multipart",
  "uvicorn",
  "pydantic",
  "sqlalchemy",
  "alembic",
  "psycopg",
  "pytest",
  "httpx",
]);
const BLOCKED_SUFFIXES = new Set([".env", ".pem", ".key", ".p12", ".pfx", ".crt", ".npmrc", ".pypirc", ".netrc"]);
const BLOCKED_FILENAMES = new Set([".npmrc", ".pypirc", ".netrc", ".git-credentials", "id_rsa", "id_ed25519"]);
const BLOCKED_NPM_SCRIPT_NAMES = new Set([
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
]);
const UNSAFE_SCRIPT_RE =
  /(?:&&|\|\||[;|`]|\$\(|curl\b|wget\b|powershell\b|cmd\s+\/c|\b(?:sh|bash|zsh)\s+-c|\beval\b|\bnode\s+-e)/i;
const ALLOWED_VITE_SCRIPT_RE = /^vite(?:\s+(?:build|preview|--host(?:\s+\S+)?|--port(?:\s+\d+)?))*$/;
const UNSAFE_NPM_VERSION_RE =
  /^(?:git\+|https?:\/\/|file:|link:|github:|gitlab:|bitbucket:|ssh:\/\/|workspace:)/i;
const PIP_NAME_RE =
  /^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9_,.-]+\])?(?:[<>!=~]{1,2}[A-Za-z0-9.*+_!-]+(?:,[<>!=~]{1,2}[A-Za-z0-9.*+_!-]+)*)?$/;

export function unsupportedStackRequested(prompt: string): boolean {
  UNSUPPORTED_STACKS.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = UNSUPPORTED_STACKS.exec(prompt)) !== null) {
    const start = Math.max(0, match.index - 24);
    const prefix = prompt.slice(start, match.index);
    if (NEGATION.test(prefix)) {
      continue;
    }
    return true;
  }
  return false;
}

export function validatePatchPath(rawPath: string): string {
  if (rawPath.includes("\\") || rawPath.includes("\0")) {
    throw new Error("Patch paths must use normalized relative POSIX paths");
  }
  if (path.posix.isAbsolute(rawPath)) {
    throw new Error("Absolute paths and path traversal are not allowed");
  }
  const parts = rawPath.split("/");
  if (parts.some((part) => part === "" || part === "." || part === "..")) {
    throw new Error("Absolute paths and path traversal are not allowed");
  }
  const normalized = path.posix.normalize(rawPath);
  if (
    !ALLOWED_ROOT_FILES.has(normalized) &&
    !ALLOWED_ROOTS.some((root) => normalized.startsWith(root))
  ) {
    throw new Error("Patch path is outside the authorized application folders");
  }
  const ext = path.posix.extname(normalized).toLowerCase();
  const base = path.posix.basename(normalized).toLowerCase();
  if (
    base === ".env" ||
    base.startsWith(".env.") ||
    BLOCKED_FILENAMES.has(base) ||
    BLOCKED_SUFFIXES.has(ext)
  ) {
    throw new Error("Credential, environment, registry config, and private-key files are not allowed");
  }
  return normalized;
}

export function validateCandidatePaths(paths: string[]): void {
  const normalized = paths.map((p) => validatePatchPath(p));
  if (new Set(normalized).size !== normalized.length) {
    throw new Error("Candidate contains duplicate normalized paths");
  }
}

export function validateDependencyManifest(filePath: string, content: string): void {
  const normalized = validatePatchPath(filePath);
  if (normalized === "frontend/package.json") {
    const manifest = JSON.parse(content) as Record<string, unknown>;
    if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) {
      throw new Error("frontend/package.json must contain a JSON object");
    }

    const allDeps = new Map<string, string>();
    for (const section of ["dependencies", "devDependencies", "optionalDependencies", "peerDependencies"]) {
      const entries = manifest[section];
      if (entries === undefined || entries === null) continue;
      if (typeof entries !== "object" || Array.isArray(entries)) {
        throw new Error(`frontend/package.json ${section} must be an object`);
      }
      for (const [pkgName, spec] of Object.entries(entries as Record<string, unknown>)) {
        allDeps.set(pkgName, String(spec ?? "").trim());
      }
    }

    const unexpected = [...allDeps.keys()].filter((d) => !ALLOWED_NPM_DEPENDENCIES.has(d)).sort();
    if (unexpected.length > 0) {
      throw new Error(`Unapproved npm dependencies: ${unexpected.join(", ")}`);
    }
    for (const [pkgName, spec] of allDeps.entries()) {
      if (!spec || UNSAFE_NPM_VERSION_RE.test(spec) || spec.includes("://")) {
        throw new Error(`Unsafe npm version specifier for ${pkgName}: ${spec}`);
      }
    }

    const scripts = manifest.scripts;
    if (scripts !== undefined && scripts !== null) {
      if (typeof scripts !== "object" || Array.isArray(scripts)) {
        throw new Error("frontend/package.json scripts must be an object");
      }
      for (const [scriptName, command] of Object.entries(scripts as Record<string, unknown>)) {
        const sname = scriptName.trim().toLowerCase();
        const cmd = String(command ?? "").trim();
        if (BLOCKED_NPM_SCRIPT_NAMES.has(sname)) {
          throw new Error(`Blocked npm lifecycle script: ${scriptName}`);
        }
        if (UNSAFE_SCRIPT_RE.test(cmd) || !ALLOWED_VITE_SCRIPT_RE.test(cmd)) {
          throw new Error(`Unsafe or non-Vite npm script '${scriptName}': ${cmd}`);
        }
      }
    }
  } else if (normalized === "backend/requirements.txt") {
    const found = new Set<string>();
    for (const rawLine of content.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) {
        continue;
      }
      if (line.startsWith("-") || line.includes("://") || line.includes(" --") || line.includes("\t--") || line.includes("@")) {
        throw new Error(`Disallowed pip option or URL in requirements.txt: ${line}`);
      }
      const compact = line.replace(/\s+/g, "");
      if (!PIP_NAME_RE.test(compact)) {
        throw new Error(`Invalid requirement specifier in requirements.txt: ${line}`);
      }
      const pkg = compact.split(/[<=>!~;[]/, 1)[0].trim();
      found.add(pkg.replace(/[-_.]+/g, "-").toLowerCase());
    }
    const unexpected = [...found].filter((d) => !ALLOWED_PYTHON_DEPENDENCIES.has(d)).sort();
    if (unexpected.length > 0) {
      throw new Error(`Unapproved Python dependencies: ${unexpected.join(", ")}`);
    }
  }
}

export function unsupportedStackMessage(): string {
  return UNSUPPORTED_STACK_MESSAGE;
}
