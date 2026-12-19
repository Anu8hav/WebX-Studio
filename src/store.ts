import crypto from "node:crypto";
import type { AgentState, EventRecord, RunRecord, RunRequest } from "./schemas.js";

function utcNow(): string {
  return new Date().toISOString();
}

function stableStringify(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => stableStringify(item)).join(",")}]`;
  }
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys
    .filter((k) => obj[k] !== undefined)
    .map((k) => `${JSON.stringify(k)}:${stableStringify(obj[k])}`)
    .join(",")}}`;
}

export class RunStore {
  private runs = new Map<string, RunRecord>();
  private idempotency = new Map<string, { requestHash: string; runId: string }>();
  private events = new Map<string, EventRecord[]>();

  createRun(
    runId: string,
    projectId: string,
    baseRevision: string,
    request: RunRequest,
    initialState: AgentState,
    idempotencyKey: string
  ): { runId: string; replay: boolean } {
    const requestJson = stableStringify(request);
    const requestHash = crypto.createHash("sha256").update(requestJson, "utf-8").digest("hex");
    const idemKey = `${projectId}\0${idempotencyKey}`;
    const existing = this.idempotency.get(idemKey);
    if (existing) {
      if (existing.requestHash !== requestHash) {
        throw new Error("Idempotency key was already used with a different request");
      }
      return { runId: existing.runId, replay: true };
    }

    const now = utcNow();
    const record: RunRecord = {
      run_id: runId,
      project_id: projectId,
      base_revision: baseRevision,
      status: "queued",
      request: structuredClone(request),
      state: structuredClone(initialState),
      created_at: now,
      updated_at: now,
    };
    this.runs.set(runId, record);
    this.idempotency.set(idemKey, { requestHash, runId });
    this.events.set(runId, [
      {
        run_id: runId,
        sequence: 1,
        stage: "supervisor",
        state: "queued",
        message: "Generation request accepted.",
        timestamp: now,
        metadata: {},
      },
    ]);
    return { runId, replay: false };
  }

  updateRun(runId: string, status: string, state: AgentState): void {
    const existing = this.runs.get(runId);
    if (!existing) return;
    existing.status = status;
    existing.state = structuredClone(state);
    existing.updated_at = utcNow();
  }

  appendEvent(
    runId: string,
    stage: string,
    state: string,
    message: string,
    metadata?: Record<string, string | number | boolean>
  ): void {
    const existing = this.runs.get(runId);
    if (!existing) return;
    const now = utcNow();
    const list = this.events.get(runId) ?? [];
    const nextSequence = list.length > 0 ? list[list.length - 1].sequence + 1 : 1;
    list.push({
      run_id: runId,
      sequence: nextSequence,
      stage,
      state,
      message: message.slice(0, 500),
      timestamp: now,
      metadata: metadata ? { ...metadata } : {},
    });
    this.events.set(runId, list);
    existing.status = state;
    existing.updated_at = now;
  }

  getRun(runId: string): RunRecord | null {
    const record = this.runs.get(runId);
    return record ? structuredClone(record) : null;
  }

  getEvents(runId: string, after = 0): EventRecord[] {
    const list = this.events.get(runId) ?? [];
    return list.filter((event) => event.sequence > after).map((e) => ({ ...e }));
  }
}
