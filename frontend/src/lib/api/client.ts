import {
  projectSummarySchema,
  type ApiResult,
  type CreateProjectInput,
  type PlanPayload,
  type ProjectSummary,
} from "./contracts";

const baseUrl = process.env.NEXT_PUBLIC_PLATFORM_API_BASE_URL?.replace(/\/$/, "");

export const apiStatus = {
  connected: Boolean(baseUrl),
  reason: baseUrl
    ? ""
    : "The workspace service is not configured. Set NEXT_PUBLIC_PLATFORM_API_BASE_URL to connect it.",
};

async function request<T>(
  path: string,
  init: RequestInit,
  signal?: AbortSignal,
  parse?: (value: unknown) => T
): Promise<ApiResult<T>> {
  if (!baseUrl) return { ok: false, reason: apiStatus.reason };

  try {
    const response = await fetch(`${baseUrl}${path}`, {
      ...init,
      signal,
      headers: { "Content-Type": "application/json", ...init.headers },
    });
    if (!response.ok) {
      return { ok: false, reason: `Workspace service returned ${response.status}.` };
    }
    const raw: unknown = await response.json();
    return { ok: true, data: parse ? parse(raw) : (raw as T) };
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      return { ok: false, reason: "Request cancelled." };
    }
    return { ok: false, reason: "Could not reach the workspace service." };
  }
}

export const platformApi = {
  listProjects: (signal?: AbortSignal) =>
    request<ProjectSummary[]>(
      "/projects",
      { method: "GET" },
      signal,
      (value) => projectSummarySchema.parse(value)
    ),

  createProject: (input: CreateProjectInput, signal?: AbortSignal) =>
    request<{ id: string }>(
      "/projects",
      {
        method: "POST",
        body: JSON.stringify(input),
        headers: { "Idempotency-Key": input.idempotencyKey },
      },
      signal
    ),

  // shortcut: approval path is provisional until the backend OpenAPI is agreed, replace when it lands.
  approvePlan: (payload: PlanPayload, signal?: AbortSignal) =>
    request<{ revisionId: string }>(
      `/projects/${encodeURIComponent(payload.projectId)}/plan/approve`,
      { method: "POST", body: JSON.stringify(payload) },
      signal
    ),
};
