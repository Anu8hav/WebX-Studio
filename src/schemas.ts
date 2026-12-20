import type { ComplianceProfile, ComplianceRegionRequest } from "./compliance.js";

export const SUPPORTED_STACK = "vue-fastapi-postgres";

export const UNSUPPORTED_STACK_MESSAGE =
  "I can currently generate projects using a Vue.js frontend and a FastAPI backend " +
  "with PostgreSQL. Please submit a request for that stack.";

export type RunStatus =
  | "queued"
  | "planning"
  | "awaiting_plan"
  | "generating"
  | "verifying"
  | "repairing"
  | "quality_review"
  | "awaiting_review"
  | "approved"
  | "rejected"
  | "failed"
  | "cancelled";

export const TERMINAL_STATES = new Set<string>([
  "approved",
  "rejected",
  "failed",
  "cancelled",
]);

export type EntityFieldType =
  | "string"
  | "integer"
  | "number"
  | "boolean"
  | "date"
  | "datetime"
  | "email";

export interface EntityField {
  name: string;
  type: EntityFieldType;
  required: boolean;
  validation?: string | null;
}

export interface EntityContract {
  name: string;
  fields: EntityField[];
}

export interface ApiOperation {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  purpose: string;
}

export interface ArchitectureContract {
  title: string;
  summary: string;
  audience: string;
  pages: string[];
  entities: EntityContract[];
  api_operations: ApiOperation[];
  acceptance_checks: string[];
  assumptions: string[];
  clarifying_questions: string[];
}

export interface FilePatch {
  path: string;
  operation?: "upsert";
  content: string;
}

export interface CodeBundle {
  files: FilePatch[];
  summary: string;
}

export interface ManualCheck {
  action: string;
  expected_result: string;
}

export interface TestAgentOutput {
  manual_checks: ManualCheck[];
}

export interface QualityFinding {
  severity: "blocking" | "warning" | "info";
  path: string;
  line: number;
  finding: string;
}

export interface QualityReview {
  findings: QualityFinding[];
  summary: string;
}

export interface SupervisorOutput {
  summary: string;
  clarifying_questions: string[];
}

export interface VerificationCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface VerificationResult {
  profile: "static_only";
  passed: boolean;
  checks: VerificationCheck[];
  acceptance_checks: string[];
  runtime_build: "not_run";
  database_persistence: "not_run";
  warning: string;
}

export interface RunRequest {
  project_id: string;
  base_revision: string;
  prompt: string;
  compliance_region?: ComplianceRegionRequest;
}

export interface EventRecord {
  run_id: string;
  sequence: number;
  stage: string;
  state: string;
  message: string;
  timestamp: string;
  metadata: Record<string, string | number | boolean>;
}

export interface AgentState {
  run_id: string;
  project_id: string;
  base_revision: string;
  prompt: string;
  stack: string;
  compliance_profile?: ComplianceProfile;
  status: string;
  supervisor_summary?: string;
  clarifying_questions?: string[];
  plan?: ArchitectureContract;
  plan_approved: boolean;
  plan_revise?: boolean;
  candidate?: Array<{ path: string; content: string }>;
  verification?: VerificationResult;
  manual_checks?: ManualCheck[];
  quality_review?: QualityReview | Record<string, never>;
  repair_count: number;
  review_approved: boolean;
  review_revise?: boolean;
  feedback?: string;
  error_category?: string;
  error_detail?: string;
  export_eligible: boolean;
}

export interface RunRecord {
  run_id: string;
  project_id: string;
  base_revision: string;
  status: string;
  request: RunRequest;
  state: AgentState;
  created_at: string;
  updated_at: string;
}

export function validateRunRequest(body: unknown): RunRequest {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    throw new Error("Request body must be a JSON object");
  }
  const obj = body as Record<string, unknown>;
  const allowed = new Set(["project_id", "base_revision", "prompt", "compliance_region"]);
  for (const key of Object.keys(obj)) {
    if (!allowed.has(key)) {
      throw new Error(`Extra field not permitted: ${key}`);
    }
  }
  const project_id = obj.project_id;
  const base_revision = obj.base_revision;
  const prompt = obj.prompt;
  const compliance_region_raw = obj.compliance_region ?? "auto";
  if (typeof project_id !== "string" || project_id.length < 1 || project_id.length > 100) {
    throw new Error("project_id must be a string between 1 and 100 characters");
  }
  if (typeof base_revision !== "string" || base_revision.length < 1 || base_revision.length > 100) {
    throw new Error("base_revision must be a string between 1 and 100 characters");
  }
  if (typeof prompt !== "string" || prompt.length < 10 || prompt.length > 12_000) {
    throw new Error("prompt must be a string between 10 and 12000 characters");
  }
  const validRegions = new Set(["auto", "india", "europe", "both", "global"]);
  if (typeof compliance_region_raw !== "string" || !validRegions.has(compliance_region_raw)) {
    throw new Error("compliance_region must be one of: auto, india, europe, both, global");
  }
  return {
    project_id,
    base_revision,
    prompt,
    compliance_region: compliance_region_raw as ComplianceRegionRequest,
  };
}

export function validateArchitectureContract(value: unknown): ArchitectureContract {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("ArchitectureContract must be an object");
  }
  const obj = value as Record<string, unknown>;
  if (typeof obj.title !== "string" || obj.title.length < 3 || obj.title.length > 120) {
    throw new Error("Invalid contract title");
  }
  if (typeof obj.summary !== "string" || obj.summary.length < 10 || obj.summary.length > 1000) {
    throw new Error("Invalid contract summary");
  }
  if (typeof obj.audience !== "string" || obj.audience.length < 3 || obj.audience.length > 300) {
    throw new Error("Invalid contract audience");
  }
  if (!Array.isArray(obj.pages) || obj.pages.length < 1 || obj.pages.length > 20) {
    throw new Error("Invalid contract pages");
  }
  if (!Array.isArray(obj.entities) || obj.entities.length < 1 || obj.entities.length > 20) {
    throw new Error("Invalid contract entities");
  }
  if (!Array.isArray(obj.api_operations) || obj.api_operations.length < 1 || obj.api_operations.length > 60) {
    throw new Error("Invalid contract api_operations");
  }
  if (!Array.isArray(obj.acceptance_checks) || obj.acceptance_checks.length < 1 || obj.acceptance_checks.length > 30) {
    throw new Error("Invalid contract acceptance_checks");
  }
  return {
    title: obj.title,
    summary: obj.summary,
    audience: obj.audience,
    pages: obj.pages.map(String),
    entities: obj.entities as EntityContract[],
    api_operations: obj.api_operations as ApiOperation[],
    acceptance_checks: obj.acceptance_checks.map(String),
    assumptions: Array.isArray(obj.assumptions) ? obj.assumptions.map(String) : [],
    clarifying_questions: Array.isArray(obj.clarifying_questions)
      ? obj.clarifying_questions.map(String)
      : [],
  };
}

export function validateCodeBundle(bundle: CodeBundle): CodeBundle {
  if (!bundle || !Array.isArray(bundle.files) || bundle.files.length < 1 || bundle.files.length > 30) {
    throw new Error("CodeBundle must contain between 1 and 30 files");
  }
  const seen = new Set<string>();
  let totalBytes = 0;
  for (const file of bundle.files) {
    if (seen.has(file.path)) {
      throw new Error("A candidate cannot contain duplicate file paths");
    }
    seen.add(file.path);
    totalBytes += Buffer.byteLength(file.content, "utf-8");
  }
  if (totalBytes > 400_000) {
    throw new Error("Candidate content exceeds the 400 KB run limit");
  }
  return bundle;
}
