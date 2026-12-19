import path from "node:path";
import { UNSUPPORTED_STACK_MESSAGE } from "./schemas.js";

const UNSUPPORTED_STACKS =
  /\b(react(?:\.js)?|next(?:\.js)?|express(?:\.js)?|node(?:\.js)?|django|flask|angular|svelte(?:kit)?|rails|spring(?:\s+boot)?|asp\.net|laravel|nest(?:\.js)?|ruby\s+on\s+rails|phoenix)\b/gi;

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
const BLOCKED_SUFFIXES = new Set([".env", ".pem", ".key", ".p12", ".pfx"]);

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
  if (BLOCKED_SUFFIXES.has(ext) || base === ".env") {
    throw new Error("Credential and private-key files are not allowed");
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
    const manifest = JSON.parse(content) as {
      dependencies?: Record<string, unknown>;
      devDependencies?: Record<string, unknown>;
    };
    const deps = new Set([
      ...Object.keys(manifest.dependencies ?? {}),
      ...Object.keys(manifest.devDependencies ?? {}),
    ]);
    const unexpected = [...deps].filter((d) => !ALLOWED_NPM_DEPENDENCIES.has(d)).sort();
    if (unexpected.length > 0) {
      throw new Error(`Unapproved npm dependencies: ${unexpected.join(", ")}`);
    }
  } else if (normalized === "backend/requirements.txt") {
    const found = new Set<string>();
    for (const line of content.split(/\r?\n/)) {
      const dependency = line.trim();
      if (!dependency || dependency.startsWith("#")) {
        continue;
      }
      const pkg = dependency.split(/[<=>!~;[]/, 1)[0].trim();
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
