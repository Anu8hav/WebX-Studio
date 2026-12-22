import { z } from "zod";

const id = z.uuid();
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const user = z.object({ id, email: z.string(), full_name: z.string().nullable() });
const file = z.object({ path: z.string(), content: z.string(), content_hash: hash });
export const dto = {
  user,
  session: z.object({ access_token: z.string().min(1), token_type: z.literal("bearer"), expires_in: z.number().positive(), user }),
  workspace: z.object({ id, name: z.string() }),
  project: z.object({ id, workspace_id: id, name: z.string(), description: z.string().nullable(), status: z.string(),
    framework: z.string().nullable(), updated_at: z.string(), snapshot_id: id.nullish(), source_hash: hash.nullish() }),
  manifest: z.object({ project_id: id, revision_id: id, source_hash: hash, files: z.array(z.object({ path: z.string(), content_hash: hash })) }),
  batch: z.object({ files: z.array(file) }),
  created: z.object({ run_id: id, project_id: id, base_revision: id, dispatched: z.boolean() }),
  run: z.object({ project_id: id, run_id: id, base_revision: id, status: z.enum(["pending","running","awaiting_user_approval","completed","cancelled","failed"]),
    candidate_id: id.nullable(), source_hash: hash.nullable(), revision_id: id.nullable(), agent_available: z.boolean(),
    phase: z.string().nullable(), plan_hash: hash.nullable(), plan: z.object({ title: z.string(), summary: z.string() }).passthrough().nullable(),
    cancellation: z.object({ delivery: z.string(), cleanup_status: z.string() }).nullable() }),
  events: z.object({ next_after: z.number().int().nonnegative(), events: z.array(z.object({ run_id: id, sequence: z.number(), stage: z.string(), message: z.string() })) }),
  candidate: z.object({ candidate_id: id, run_id: id, base_revision: id, source_hash: hash, committed: z.boolean(), files: z.array(file) }),
  ack: z.object({ run_id: id, command_id: id, status: z.enum(["pending","applied","failed"]) }),
  preview: z.object({ run_id: id, candidate_id: id, source_hash: hash, status: z.enum(["not_started","starting","running","stopping","stopped","expired","failed"]), expires_at: z.string().nullable() }),
  url: z.object({ preview_url: z.string() }),
  commit: z.object({ project_id: id, revision_id: id, source_hash: hash, committed: z.literal(true) }),
  resumed: z.object({ run_id: id, dispatched: z.literal(true) }),
  reopened: z.object({ id, status: z.string() }),
  ok: z.object({ ok: z.literal(true) }),
};
export type Session = z.infer<typeof dto.session>;
export type Run = z.infer<typeof dto.run>;
export type Candidate = z.infer<typeof dto.candidate>;
export type Project = z.infer<typeof dto.project>;

export class WorkspaceError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

export function workspaceClient(token?: string, expired?: () => void, base = process.env.NEXT_PUBLIC_PLATFORM_API_BASE_URL || "/api/workspace") {
  const pending = new Map<string, string>();
  async function request<T>(path: string, schema: z.ZodType<T>, method = "GET", body?: unknown, keyed = false) {
    if (!base) throw new Error("Configure NEXT_PUBLIC_PLATFORM_API_BASE_URL to connect to Workspace.");
    if (!/^\/(auth|workspaces|projects)(\/|$|\?)/.test(path)) throw new Error("Invalid Workspace endpoint.");
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = "Bearer " + token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const payload = JSON.stringify(body);
    const intent = [method, path, payload].join(" ");
    if (keyed) {
      const key = pending.get(intent) ?? crypto.randomUUID();
      pending.set(intent, key);
      headers["Idempotency-Key"] = key;
    }
    let response;
    try {
      response = await fetch(base.replace(/\/$/, "") + path, { method, headers, body: payload,
        cache: "no-store", credentials: "omit", redirect: "error", referrerPolicy: "no-referrer", signal: AbortSignal.timeout(45000) });
    } catch { throw new Error("Workspace could not be reached. Retry the request."); }
    if (!response.ok) {
      if (response.status === 401 && token) expired?.();
      const detail = (await response.json().catch(() => null))?.detail;
      throw new WorkspaceError(response.status, (typeof detail === "string" ? detail : "Workspace request failed") + " (" + response.status + ")");
    }
    const result = schema.safeParse(await response.json());
    if (!result.success) throw new Error("Workspace returned an unexpected response.");
    pending.delete(intent);
    return result.data;
  }
  return request;
}

export function commitBody(run: Run, candidate: Candidate) {
  if (run.status !== "awaiting_user_approval" || candidate.committed || run.candidate_id !== candidate.candidate_id ||
      run.source_hash !== candidate.source_hash || run.base_revision !== candidate.base_revision || run.run_id !== candidate.run_id)
    throw new Error("Candidate changed. Review the latest files before approving.");
  return { project_id: run.project_id, expected_revision: candidate.base_revision, run_id: run.run_id,
    candidate_id: candidate.candidate_id, source_hash: candidate.source_hash, approved: true };
}

export async function savedSource(request: ReturnType<typeof workspaceClient>, project: Project) {
  const path = "/projects/" + project.id + "/source";
  const revision = project.snapshot_id;
  if (!revision) throw new Error("Project head is unavailable.");
  const manifest = await request(path + "?revision_id=" + revision, dto.manifest);
  if (manifest.project_id !== project.id || manifest.revision_id !== revision || manifest.source_hash !== project.source_hash)
    throw new Error("Project head changed. Reopen the project.");
  const files: Record<string,string> = Object.create(null);
  async function batch(entries: typeof manifest.files): Promise<void> {
    try {
      const result = await request(path + "/batch", dto.batch, "POST", { revision_id: revision, paths: entries.map(e => e.path) });
      const expected = new Map(entries.map(e => [e.path,e.content_hash]));
      for (const f of result.files) {
        if (expected.get(f.path) !== f.content_hash || !expected.delete(f.path)) throw new Error("Source file mismatch.");
        files[f.path] = f.content;
      }
      if (expected.size) throw new Error("Source batch was incomplete.");
    } catch (e) {
      if (!(e instanceof WorkspaceError && e.status === 413 && entries.length > 1)) throw e;
      const mid = Math.ceil(entries.length / 2);
      await batch(entries.slice(0,mid));
      await batch(entries.slice(mid));
    }
  }
  for (let i = 0; i < manifest.files.length; i += 25) await batch(manifest.files.slice(i,i+25));
  return files;
}

export function previewAddress(raw: string, platform: string, workspace: string) {
  const url = new URL(raw);
  if (url.protocol !== "https:" || url.username || url.password || [new URL(platform).origin, new URL(workspace, platform).origin].includes(url.origin))
    throw new Error("Workspace returned an unsafe preview address.");
  return url.href;
}
