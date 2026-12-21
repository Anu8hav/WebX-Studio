import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import express, { type NextFunction, type Request, type Response } from "express";
import { getPolicyPackCatalog, resolveComplianceProfile } from "./src/compliance.js";
import { OrchestrationEngine } from "./src/graph.js";
import { ModelServiceError, createModel } from "./src/model.js";
import { unsupportedStackMessage, unsupportedStackRequested } from "./src/policy.js";
import * as prompts from "./src/prompts.js";
import {
  SUPPORTED_STACK,
  TERMINAL_STATES,
  validateRunRequest,
  type AgentState,
  type ArchitectureContract,
} from "./src/schemas.js";
import { loadSettings } from "./src/settings.js";
import { RunStore } from "./src/store.js";
import { buildZipArchive } from "./src/zip.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = __dirname.endsWith(`${path.sep}dist`) ? path.dirname(__dirname) : __dirname;
const DOCS_DIR = path.join(ROOT_DIR, "docs");
const BENCHMARK_PATH = path.join(ROOT_DIR, "benchmark", "tasks.json");

const settings = loadSettings();
if (settings.appEnv === "production" && !settings.apiKey) {
  throw new Error("API_KEY is required when APP_ENV=production");
}

const store = new RunStore();
const model = createModel(settings);
const activeControllers = new Map<string, AbortController>();
const runOrder: string[] = [];

const progressCallback = (
  runId: string,
  stage: string,
  status: string,
  message: string,
  metadata?: Record<string, string | number | boolean>
) => {
  store.appendEvent(runId, stage, status, message, metadata);
};

const engine = new OrchestrationEngine(model, progressCallback, settings.maxRepairs);

const app = express();
app.disable("x-powered-by");
app.use(express.json({ limit: "2mb" }));

// Baseline security headers (avoid X-Frame-Options so AI Studio preview iframe works)
app.use((_req: Request, res: Response, next: NextFunction) => {
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
  next();
});

function verifyApiKey(req: Request, res: Response, next: NextFunction): void {
  if (!settings.apiKey) {
    next();
    return;
  }
  const provided = req.header("X-API-Key") ?? "";
  const expectedBuf = Buffer.from(settings.apiKey, "utf-8");
  const providedBuf = Buffer.from(provided, "utf-8");
  if (
    expectedBuf.length !== providedBuf.length ||
    !crypto.timingSafeEqual(expectedBuf, providedBuf)
  ) {
    res.status(401).json({ detail: "Invalid or missing API key" });
    return;
  }
  next();
}

function launchTask(runId: string, work: (signal: AbortSignal) => Promise<void>): void {
  if (activeControllers.has(runId)) {
    const err = new Error("This run is already processing") as Error & { status?: number };
    err.status = 409;
    throw err;
  }
  if (activeControllers.size >= settings.maxRunsPerProcess) {
    const err = new Error("Run capacity is currently full") as Error & { status?: number };
    err.status = 429;
    throw err;
  }

  const controller = new AbortController();
  activeControllers.set(runId, controller);

  const runRecord = store.getRun(runId);
  const elapsedMs = runRecord ? Date.now() - Date.parse(runRecord.created_at) : 0;
  const remainingMs = settings.maxRunDurationSeconds * 1000 - elapsedMs;
  const deadlineTimer =
    remainingMs > 0
      ? setTimeout(() => {
          controller.abort(new Error("RUN_BUDGET_EXHAUSTED"));
        }, remainingMs)
      : null;

  void (async () => {
    try {
      if (remainingMs <= 0) {
        throw new Error("RUN_BUDGET_EXHAUSTED");
      }
      await work(controller.signal);
    } catch (err) {
      const current = store.getRun(runId);
      const state: AgentState = current?.state ?? {
        run_id: runId,
        project_id: "unknown",
        base_revision: "local",
        prompt: "",
        stack: SUPPORTED_STACK,
        status: "failed",
        repair_count: 0,
        plan_approved: false,
        review_approved: false,
        export_eligible: false,
      };
      if (controller.signal.aborted) {
        const reason = controller.signal.reason;
        if (reason instanceof Error && reason.message === "RUN_BUDGET_EXHAUSTED") {
          state.status = "failed";
          state.error_category = "run_time_budget_exhausted";
          store.updateRun(runId, "failed", state);
          progressCallback(runId, "run", "failed", "Run time budget was exhausted.");
        } else {
          state.status = "cancelled";
          store.updateRun(runId, "cancelled", state);
          progressCallback(runId, "run", "cancelled", "Run cancellation was requested.");
        }
      } else {
        const message =
          err instanceof ModelServiceError || err instanceof Error
            ? err.message
            : "Run failed. Check model connectivity or service diagnostics.";
        state.status = "failed";
        state.error_detail = message;
        state.error_category =
          err instanceof ModelServiceError ? "model_unavailable" : "orchestration_error";
        store.updateRun(runId, "failed", state);
        progressCallback(runId, "run", "failed", message);
      }
    } finally {
      if (deadlineTimer) clearTimeout(deadlineTimer);
      activeControllers.delete(runId);
    }
  })();
}

// Health check (unauthenticated so container orchestrators can probe)
app.get("/healthz", (_req: Request, res: Response) => {
  res.json({
    status: "ok",
    stack: SUPPORTED_STACK,
    model_mode: model.mode,
    model_name: model.modelName,
    api_key_required: Boolean(settings.apiKey),
  });
});

// Headless API root status (no UI served by the orchestrator)
app.get("/", (_req: Request, res: Response) => {
  res.json({
    service: "site-studio-agent-orchestrator",
    status: "ok",
    mode: "headless_api",
    health: "/healthz",
    meta: "/v1/meta",
  });
});

// Protected API routes
app.get("/v1/meta", verifyApiKey, (_req: Request, res: Response) => {
  res.json({
    stack: SUPPORTED_STACK,
    stack_label: "Vue.js 3 (Vite) + FastAPI + PostgreSQL",
    model_mode: model.mode,
    model_name: model.modelName,
    ollama_model: settings.ollamaModel,
    ollama_configured: Boolean(settings.ollamaBaseUrl),
    max_repairs: settings.maxRepairs,
    max_runs_per_process: settings.maxRunsPerProcess,
    agents: [
      { id: "supervisor", name: "Supervisor", description: "Scopes request and flags only blocking unknowns.", prompt: prompts.SUPERVISOR },
      { id: "architecture", name: "Architecture", description: "Creates editable UI, entity, API, and check contract.", prompt: prompts.ARCHITECT },
      { id: "code_generation", name: "Code generation", description: "Emits Vue 3, FastAPI, PostgreSQL, and preview.html.", prompt: prompts.GENERATOR },
      { id: "testing", name: "Testing", description: "Runs static verification checks and proposes manual checks.", prompt: prompts.TESTER },
      { id: "debugging", name: "Debugging", description: "Repairs failed checks within a strict repair budget.", prompt: prompts.DEBUGGER },
      { id: "code_quality", name: "Code quality", description: "Reviews blockers, validation, and preview safety.", prompt: prompts.QUALITY },
    ],
    allowlists: {
      npm: ["vue", "vite", "@vitejs/plugin-vue"],
      python: [
        "fastapi",
        "python-multipart",
        "uvicorn",
        "pydantic",
        "sqlalchemy",
        "alembic",
        "psycopg",
        "pytest",
        "httpx",
      ],
      roots: ["frontend/", "backend/", "tests/", "README.md"],
    },
    compliance_packs: getPolicyPackCatalog(),
  });
});

app.get("/v1/benchmark/tasks", verifyApiKey, (_req: Request, res: Response) => {
  try {
    const raw = fs.readFileSync(BENCHMARK_PATH, "utf-8");
    const tasks = JSON.parse(raw);
    res.json({ tasks });
  } catch {
    res.json({ tasks: [] });
  }
});

const DOC_FILES: Record<string, { title: string; file: string }> = {
  "end-to-end-playbook": { title: "End-to-End Playbook (Start Here)", file: "END_TO_END_PLAYBOOK.md" },
  "complete-local-guide": { title: "Complete Local Setup & Files", file: "COMPLETE_LOCAL_GUIDE.md" },
  "workflow-walkthrough": { title: "Step-by-Step Workflow", file: "WORKFLOW_WALKTHROUGH.md" },
  "local-ollama": { title: "Local Ollama Setup", file: "LOCAL_OLLAMA_SETUP.md" },
  "live-preview": { title: "Live Preview & Docker Guide", file: "LIVE_PREVIEW_ARCHITECTURE.md" },
};

app.get("/v1/docs", verifyApiKey, (_req: Request, res: Response) => {
  const docs = Object.entries(DOC_FILES).map(([slug, info]) => {
    const resolved = path.resolve(DOCS_DIR, info.file);
    let content = "";
    if (resolved.startsWith(DOCS_DIR + path.sep) && fs.existsSync(resolved)) {
      content = fs.readFileSync(resolved, "utf-8");
    }
    return { slug, title: info.title, content };
  });
  res.json({ docs });
});

app.get("/v1/runs", verifyApiKey, (_req: Request, res: Response) => {
  const recent = runOrder
    .slice(-20)
    .reverse()
    .map((id) => store.getRun(id))
    .filter((r): r is NonNullable<typeof r> => r !== null)
    .map((r) => ({
      run_id: r.run_id,
      project_id: r.project_id,
      status: r.status,
      title: r.state.plan?.title ?? r.request.prompt.slice(0, 48),
      created_at: r.created_at,
      updated_at: r.updated_at,
    }));
  res.json({ runs: recent });
});

app.post("/v1/runs", verifyApiKey, (req: Request, res: Response) => {
  const idempotencyKey = (req.header("Idempotency-Key") ?? "").trim();
  if (idempotencyKey.length < 8 || idempotencyKey.length > 128) {
    res.status(400).json({ detail: "Idempotency-Key header must be 8-128 characters." });
    return;
  }

  let payload;
  try {
    payload = validateRunRequest(req.body);
  } catch (err) {
    res.status(422).json({ detail: err instanceof Error ? err.message : "Invalid request payload" });
    return;
  }

  if (unsupportedStackRequested(payload.prompt)) {
    res.status(422).json({ detail: unsupportedStackMessage() });
    return;
  }

  const runId = crypto.randomUUID();
  const complianceProfile = resolveComplianceProfile(payload.prompt, payload.compliance_region);
  const initialState: AgentState = {
    run_id: runId,
    project_id: payload.project_id,
    base_revision: payload.base_revision,
    prompt: payload.prompt,
    stack: SUPPORTED_STACK,
    compliance_profile: complianceProfile,
    status: "queued",
    repair_count: 0,
    plan_approved: false,
    review_approved: false,
    export_eligible: false,
  };

  let created: { runId: string; replay: boolean };
  try {
    created = store.createRun(
      runId,
      payload.project_id,
      payload.base_revision,
      payload,
      initialState,
      idempotencyKey
    );
  } catch (err) {
    res.status(409).json({ detail: err instanceof Error ? err.message : "Idempotency conflict" });
    return;
  }

  if (!created.replay) {
    runOrder.push(created.runId);
    try {
      launchTask(created.runId, async (signal) => {
        const result = await engine.runToPlanGate(initialState, signal);
        store.updateRun(created.runId, result.status, result);
      });
    } catch (err) {
      const status = (err as { status?: number }).status ?? 500;
      progressCallback(
        created.runId,
        "run",
        "failed",
        "Run capacity is currently full; submit the request again with a new key."
      );
      res.status(status).json({ detail: err instanceof Error ? err.message : "Could not start run" });
      return;
    }
  }

  const current = store.getRun(created.runId);
  res.status(202).json({
    run_id: created.runId,
    status: current?.status ?? "queued",
    idempotent_replay: created.replay,
  });
});

app.get("/v1/runs/:runId", verifyApiKey, (req: Request, res: Response) => {
  const run = store.getRun(req.params.runId);
  if (!run) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }
  res.json(run);
});

app.get("/v1/runs/:runId/events", verifyApiKey, (req: Request, res: Response) => {
  const { runId } = req.params;
  if (!store.getRun(runId)) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }

  const afterRaw = Number(req.query.after ?? "0");
  let cursor = Number.isFinite(afterRaw) && afterRaw >= 0 ? Math.trunc(afterRaw) : 0;

  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache");
  res.setHeader("Connection", "keep-alive");
  res.setHeader("X-Accel-Buffering", "no");
  res.flushHeaders();

  let closed = false;
  req.on("close", () => {
    closed = true;
    clearInterval(poller);
  });

  const flush = () => {
    if (closed) return;
    const events = store.getEvents(runId, cursor);
    for (const event of events) {
      cursor = event.sequence;
      res.write(`id: ${cursor}\nevent: progress\ndata: ${JSON.stringify(event)}\n\n`);
    }
    const run = store.getRun(runId);
    if (run && TERMINAL_STATES.has(run.status)) {
      closed = true;
      clearInterval(poller);
      res.end();
      return;
    }
    if (events.length === 0) {
      res.write(": keep-alive\n\n");
    }
  };

  flush();
  const poller = setInterval(flush, 350);
});

app.post("/v1/runs/:runId/plan-approval", verifyApiKey, (req: Request, res: Response) => {
  const { runId } = req.params;
  const run = store.getRun(runId);
  if (!run) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }
  if (run.status !== "awaiting_plan") {
    res.status(409).json({ detail: "Run is not waiting for plan approval" });
    return;
  }
  const body = (req.body ?? {}) as {
    approved?: boolean;
    revise?: boolean;
    feedback?: string;
    edited_plan?: ArchitectureContract;
  };
  const decision = {
    approved: Boolean(body.approved),
    revise: Boolean(body.revise),
    feedback: typeof body.feedback === "string" ? body.feedback.slice(0, 2000) : undefined,
    edited_plan: body.edited_plan,
  };

  try {
    launchTask(runId, async (signal) => {
      const result = await engine.resumeFromPlanGate(run.state, decision, signal);
      store.updateRun(runId, result.status, result);
    });
  } catch (err) {
    const status = (err as { status?: number }).status ?? 409;
    res.status(status).json({ detail: err instanceof Error ? err.message : "Could not resume run" });
    return;
  }

  res.json({ run_id: runId, status: "resuming" });
});

app.post("/v1/runs/:runId/review", verifyApiKey, (req: Request, res: Response) => {
  const { runId } = req.params;
  const run = store.getRun(runId);
  if (!run) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }
  if (run.status !== "awaiting_review") {
    res.status(409).json({ detail: "Run is not waiting for candidate review" });
    return;
  }
  const body = (req.body ?? {}) as {
    approved?: boolean;
    request_changes?: boolean;
    feedback?: string;
  };
  const decision = {
    approved: Boolean(body.approved),
    request_changes: Boolean(body.request_changes),
    feedback: typeof body.feedback === "string" ? body.feedback.slice(0, 2000) : undefined,
  };

  try {
    launchTask(runId, async (signal) => {
      const result = await engine.resumeFromCandidateReview(run.state, decision, signal);
      store.updateRun(runId, result.status, result);
    });
  } catch (err) {
    const status = (err as { status?: number }).status ?? 409;
    res.status(status).json({ detail: err instanceof Error ? err.message : "Could not resume run" });
    return;
  }

  res.json({ run_id: runId, status: "resuming" });
});

app.post("/v1/runs/:runId/cancel", verifyApiKey, (req: Request, res: Response) => {
  const { runId } = req.params;
  const run = store.getRun(runId);
  if (!run) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }
  if (TERMINAL_STATES.has(run.status)) {
    res.status(409).json({ detail: "Run is already complete" });
    return;
  }
  const controller = activeControllers.get(runId);
  if (controller) {
    controller.abort(new Error("USER_CANCELLED"));
  } else {
    const nextState: AgentState = { ...run.state, status: "cancelled" };
    store.updateRun(runId, "cancelled", nextState);
    progressCallback(runId, "run", "cancelled", "Run cancellation was requested.");
  }
  res.json({ run_id: runId, status: "cancelling" });
});

app.get("/v1/runs/:runId/export.zip", verifyApiKey, (req: Request, res: Response) => {
  const run = store.getRun(req.params.runId);
  if (!run) {
    res.status(404).json({ detail: "Run not found" });
    return;
  }
  if (run.status !== "approved") {
    res.status(409).json({
      detail: "Run must be explicitly approved before exporting a ZIP archive.",
    });
    return;
  }
  const files = run.state.candidate ?? [];
  if (files.length === 0) {
    res.status(409).json({ detail: "No generated files are available for this run." });
    return;
  }
  const slug = (run.state.plan?.title ?? "site-studio-app")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "") || "site-studio-app";
  const zipBuffer = buildZipArchive(files);
  res.setHeader("Content-Type", "application/zip");
  res.setHeader("Content-Disposition", `attachment; filename="${slug}.zip"`);
  res.setHeader("Content-Length", String(zipBuffer.length));
  res.send(zipBuffer);
});

// Return JSON 404 for unknown paths (headless API service)
app.get("*", (_req: Request, res: Response) => {
  res.status(404).json({ detail: "Endpoint not found" });
});

app.listen(settings.appPort, settings.appHost, () => {
  console.log(
    `Site Studio Orchestrator listening on http://${settings.appHost}:${settings.appPort} ` +
      `(mode=${model.mode}, model=${model.modelName})`
  );
});
