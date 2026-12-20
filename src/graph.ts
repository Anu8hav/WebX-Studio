import { formatCompliancePromptBlock, resolveComplianceProfile, type ComplianceProfile } from "./compliance.js";
import type { StructuredModel } from "./model.js";
import { validateCandidatePaths, validateDependencyManifest } from "./policy.js";
import * as prompts from "./prompts.js";
import {
  validateArchitectureContract,
  validateCodeBundle,
  type AgentState,
  type ArchitectureContract,
  type CodeBundle,
  type QualityReview,
  type SupervisorOutput,
  type TestAgentOutput,
} from "./schemas.js";
import { verifyCandidate } from "./verification.js";

export type ProgressCallback = (
  runId: string,
  stage: string,
  status: string,
  message: string,
  metadata?: Record<string, string | number | boolLike>
) => void;

type boolLike = boolean;

const PROGRESS_HEARTBEAT_MS = 10_000;

function jsonContext(value: unknown): string {
  return JSON.stringify(value);
}

function mergeCandidate(
  existing: Array<{ path: string; content: string }>,
  patches: Array<{ path: string; content: string }>
): Array<{ path: string; content: string }> {
  const byPath = new Map<string, { path: string; content: string }>();
  for (const file of existing) {
    byPath.set(file.path, file);
  }
  for (const patch of patches) {
    byPath.set(patch.path, patch);
  }
  return [...byPath.values()].sort((a, b) => a.path.localeCompare(b.path));
}

function validateAndNormalizeBundle(bundle: CodeBundle): Array<{ path: string; content: string }> {
  validateCodeBundle(bundle);
  validateCandidatePaths(bundle.files.map((f) => f.path));
  for (const file of bundle.files) {
    validateDependencyManifest(file.path, file.content);
  }
  return bundle.files.map((f) => ({ path: f.path, content: f.content }));
}

async function generateWithProgress<T>(
  model: StructuredModel,
  progress: ProgressCallback,
  state: AgentState,
  stage: string,
  status: string,
  heartbeatMessage: string,
  role: string,
  instructions: string,
  context: string,
  schemaKind: "SupervisorOutput" | "ArchitectureContract" | "CodeBundle" | "TestAgentOutput" | "QualityReview",
  signal: AbortSignal
): Promise<T> {
  const timer = setInterval(() => {
    if (!signal.aborted) {
      progress(state.run_id, stage, status, heartbeatMessage);
    }
  }, PROGRESS_HEARTBEAT_MS);
  try {
    return await model.generate<T>(role, instructions, context, schemaKind, signal);
  } finally {
    clearInterval(timer);
  }
}

export interface PlanApprovalDecision {
  approved: boolean;
  revise?: boolean;
  feedback?: string;
  edited_plan?: ArchitectureContract;
}

export interface CandidateReviewDecision {
  approved: boolean;
  request_changes?: boolean;
  feedback?: string;
}

export class OrchestrationEngine {
  constructor(
    private readonly model: StructuredModel,
    private readonly progress: ProgressCallback,
    private readonly maxRepairs: number
  ) {}

  private activeProfile(state: AgentState): ComplianceProfile {
    return state.compliance_profile ?? resolveComplianceProfile(state.prompt, "auto");
  }

  async runToPlanGate(state: AgentState, signal: AbortSignal): Promise<AgentState> {
    const next: AgentState = structuredClone(state);
    const profile = this.activeProfile(next);
    next.compliance_profile = profile;

    // 1. Supervisor
    this.progress(
      next.run_id,
      "supervisor",
      "planning",
      `Supervisor is reviewing the request (${profile.label}).`,
      { adapter: this.model.mode, region: profile.region }
    );
    const supervisorOut = await generateWithProgress<SupervisorOutput>(
      this.model,
      this.progress,
      next,
      "supervisor",
      "planning",
      "Supervisor is still reviewing the request.",
      "supervisor",
      prompts.SUPERVISOR,
      `${next.prompt}\n\n${formatCompliancePromptBlock(profile)}`,
      "SupervisorOutput",
      signal
    );
    next.supervisor_summary = supervisorOut.summary;
    next.clarifying_questions = Array.isArray(supervisorOut.clarifying_questions)
      ? supervisorOut.clarifying_questions
      : [];
    next.status = "planning";

    // 2. Architecture
    this.progress(
      next.run_id,
      "architecture",
      "planning",
      `Architecture contract is being prepared (${profile.label}).`
    );
    const planRaw = await generateWithProgress<ArchitectureContract>(
      this.model,
      this.progress,
      next,
      "architecture",
      "planning",
      "Architecture agent is still preparing the contract.",
      "architecture",
      prompts.ARCHITECT,
      jsonContext({
        prompt: next.prompt,
        supervisor_summary: next.supervisor_summary,
        clarifying_questions: next.clarifying_questions,
        target: next.stack,
        compliance_profile: profile,
        compliance_rules: formatCompliancePromptBlock(profile),
      }),
      "ArchitectureContract",
      signal
    );
    const plan = validateArchitectureContract(planRaw);
    const extraQuestions = [...next.clarifying_questions, ...profile.clarifying_questions];
    if (extraQuestions.length > 0) {
      plan.clarifying_questions = [
        ...new Set([...plan.clarifying_questions, ...extraQuestions]),
      ].slice(0, 6);
    }
    next.plan = plan;
    next.status = "awaiting_plan";

    // Interrupt 1: Plan Approval
    this.progress(
      next.run_id,
      "plan_approval",
      "awaiting_plan",
      "Plan is ready for human review."
    );
    return next;
  }

  async resumeFromPlanGate(
    state: AgentState,
    decision: PlanApprovalDecision,
    signal: AbortSignal
  ): Promise<AgentState> {
    const next: AgentState = structuredClone(state);
    const feedback = (decision.feedback ?? "").trim();

    if (decision.revise) {
      next.plan_approved = false;
      next.plan_revise = true;
      next.feedback = feedback;
      next.status = "planning";
      this.progress(
        next.run_id,
        "plan_approval",
        "planning",
        "Refining architecture plan with your additional requirements."
      );
      this.progress(
        next.run_id,
        "architecture",
        "planning",
        "Refining architecture contract with your additional requirements."
      );
      const profile = this.activeProfile(next);
      const revisedRaw = await generateWithProgress<ArchitectureContract>(
        this.model,
        this.progress,
        next,
        "architecture",
        "planning",
        "Architecture agent is still preparing the contract.",
        "architecture",
        prompts.ARCHITECT,
        jsonContext({
          prompt: next.prompt,
          supervisor_summary: next.supervisor_summary,
          clarifying_questions: next.clarifying_questions,
          previous_plan: next.plan,
          plan_feedback: feedback,
          target: next.stack,
          compliance_profile: profile,
          compliance_rules: formatCompliancePromptBlock(profile),
        }),
        "ArchitectureContract",
        signal
      );
      next.plan = validateArchitectureContract(revisedRaw);
      next.plan_revise = false;
      next.feedback = "";
      next.status = "awaiting_plan";
      this.progress(
        next.run_id,
        "plan_approval",
        "awaiting_plan",
        "Updated plan is ready for human review."
      );
      return next;
    }

    if (!decision.approved) {
      next.plan_approved = false;
      next.plan_revise = false;
      next.feedback = feedback;
      next.status = "rejected";
      this.progress(
        next.run_id,
        "plan_approval",
        "rejected",
        "Plan was rejected by the reviewer."
      );
      return next;
    }

    if (decision.edited_plan) {
      next.plan = validateArchitectureContract(decision.edited_plan);
    }
    next.plan_approved = true;
    next.plan_revise = false;
    next.feedback = feedback;
    next.status = "generating";
    this.progress(
      next.run_id,
      "plan_approval",
      "generating",
      "Plan approved; candidate generation started."
    );

    return this.runGenerationAndVerification(next, signal);
  }

  private async runGenerationAndVerification(
    next: AgentState,
    signal: AbortSignal
  ): Promise<AgentState> {
    if (!next.plan) {
      throw new Error("Missing architecture plan before code generation");
    }

    const profile = this.activeProfile(next);
    next.compliance_profile = profile;
    const hasPrevious = (next.candidate?.length ?? 0) > 0;
    // 3. Code Generation
    this.progress(
      next.run_id,
      "code_generation",
      "generating",
      hasPrevious && next.feedback
        ? "Applying your requested changes to project files and live preview."
        : `Code-generation agent is building project files (${profile.label}).`
    );
    const bundle = await generateWithProgress<CodeBundle>(
      this.model,
      this.progress,
      next,
      "code_generation",
      "generating",
      "Code-generation agent is still preparing project files.",
      "code_generation",
      prompts.GENERATOR,
      jsonContext({
        prompt: next.prompt,
        contract: next.plan,
        compliance_profile: profile,
        compliance_rules: formatCompliancePromptBlock(profile),
        previous_candidate: next.candidate ?? [],
        review_feedback: next.feedback ?? "",
        return_only_changed_files: hasPrevious,
      }),
      "CodeBundle",
      signal
    );
    next.candidate = mergeCandidate(
      next.candidate ?? [],
      validateAndNormalizeBundle(bundle)
    );
    validateCandidatePaths(next.candidate.map((f) => f.path));
    next.feedback = "";
    next.review_revise = false;
    next.status = "verifying";

    // Bounded Testing <-> Debugging <-> Quality Loop
    while (true) {
      // 4. Testing + Static Verification
      this.progress(
        next.run_id,
        "testing",
        "verifying",
        `Testing agent is running static, privacy, and WCAG 2.1 AA checks (${profile.label}).`
      );
      const verification = verifyCandidate(
        next.candidate,
        next.plan.acceptance_checks,
        profile
      );
      next.verification = verification;

      const testOut = await generateWithProgress<TestAgentOutput>(
        this.model,
        this.progress,
        next,
        "testing",
        "verifying",
        "Testing agent is still preparing checks.",
        "testing",
        prompts.TESTER,
        jsonContext({
          failed_static_checks: verification.checks.filter((c) => !c.passed),
          candidate_paths: next.candidate.map((f) => f.path),
        }),
        "TestAgentOutput",
        signal
      );
      next.manual_checks = Array.isArray(testOut.manual_checks) ? testOut.manual_checks : [];

      this.progress(
        next.run_id,
        "testing",
        verification.passed ? "quality_review" : "repairing",
        "Static checks completed; generated code was not executed.",
        { passed: verification.passed, repair_count: next.repair_count }
      );

      if (!verification.passed) {
        if (next.repair_count < this.maxRepairs) {
          await this.runDebugger(next, signal);
          continue;
        }
        next.status = "failed";
        next.error_category = "verification_failed";
        this.progress(
          next.run_id,
          "run",
          "failed",
          "Run stopped after the bounded repair budget; the candidate was not approved.",
          { repair_count: next.repair_count }
        );
        return next;
      }

      // 5. Code Quality Review
      this.progress(
        next.run_id,
        "code_quality",
        "quality_review",
        "Code quality agent is reviewing the candidate."
      );
      const reviewRaw = await generateWithProgress<QualityReview>(
        this.model,
        this.progress,
        next,
        "code_quality",
        "quality_review",
        "Code quality agent is still reviewing the candidate.",
        "code_quality",
        prompts.QUALITY,
        jsonContext({
          contract: next.plan,
          compliance_profile: profile,
          compliance_rules: formatCompliancePromptBlock(profile),
          candidate_files: next.candidate,
          static_verification: verification,
        }),
        "QualityReview",
        signal
      );
      const knownPaths = new Set(next.candidate.map((f) => f.path));
      const findings = (Array.isArray(reviewRaw.findings) ? reviewRaw.findings : []).filter(
        (f) => knownPaths.has(f.path)
      );
      next.quality_review = {
        summary: reviewRaw.summary || "Quality review completed.",
        findings,
      };
      const hasBlocking = findings.some((f) => f.severity === "blocking");
      if (hasBlocking) {
        if (next.repair_count < this.maxRepairs) {
          await this.runDebugger(next, signal);
          continue;
        }
        next.status = "failed";
        next.error_category = "verification_failed";
        this.progress(
          next.run_id,
          "run",
          "failed",
          "Run stopped after the bounded repair budget due to blocking quality findings.",
          { repair_count: next.repair_count }
        );
        return next;
      }

      // Interrupt 2: Candidate Review
      next.status = "awaiting_review";
      this.progress(
        next.run_id,
        "human_review",
        "awaiting_review",
        "Verified candidate is ready for human review and live preview."
      );
      return next;
    }
  }

  private async runDebugger(state: AgentState, signal: AbortSignal): Promise<void> {
    const profile = this.activeProfile(state);
    const attempt = state.repair_count + 1;
    this.progress(
      state.run_id,
      "debugging",
      "repairing",
      "Debugging agent is addressing the smallest set of reported findings.",
      { repair_count: attempt }
    );
    const failedChecks = (state.verification?.checks ?? []).filter((c) => !c.passed);
    const blockingFindings = (
      state.quality_review && "findings" in state.quality_review
        ? state.quality_review.findings
        : []
    ).filter((f) => f.severity === "blocking");

    const bundle = await generateWithProgress<CodeBundle>(
      this.model,
      this.progress,
      state,
      "debugging",
      "repairing",
      "Debugging agent is still addressing reported findings.",
      "debugging",
      prompts.DEBUGGER,
      jsonContext({
        compliance_profile: profile,
        compliance_rules: formatCompliancePromptBlock(profile),
        failed_static_checks: failedChecks,
        blocking_quality_findings: blockingFindings,
        candidate_files: state.candidate ?? [],
      }),
      "CodeBundle",
      signal
    );
    state.candidate = mergeCandidate(
      state.candidate ?? [],
      validateAndNormalizeBundle(bundle)
    );
    state.repair_count = attempt;
    state.quality_review = {};
    state.status = "verifying";
  }

  async resumeFromCandidateReview(
    state: AgentState,
    decision: CandidateReviewDecision,
    signal: AbortSignal
  ): Promise<AgentState> {
    const next: AgentState = structuredClone(state);
    const feedback = (decision.feedback ?? "").trim();
    if (decision.request_changes) {
      next.review_approved = false;
      next.review_revise = true;
      next.feedback = feedback;
      next.repair_count = 0;
      next.quality_review = {};
      next.status = "generating";
      next.export_eligible = false;
      this.progress(
        next.run_id,
        "human_review",
        "generating",
        "Applying requested changes and regenerating candidate."
      );
      return this.runGenerationAndVerification(next, signal);
    }
    const approved = Boolean(decision.approved);
    next.review_approved = approved;
    next.review_revise = false;
    next.feedback = feedback;
    next.status = approved ? "approved" : "rejected";
    next.export_eligible = false;
    this.progress(
      next.run_id,
      "human_review",
      next.status,
      approved
        ? "Candidate approved; full isolated build runner remains required before production deployment."
        : "Candidate was rejected by the reviewer."
    );
    return next;
  }
}
