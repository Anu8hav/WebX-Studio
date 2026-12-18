import { z } from "zod";

export type AppMode = "working" | "visual";

export interface ProjectSummary {
  id: string;
  title: string;
  mode: AppMode;
  status: "draft" | "ready";
  updatedLabel: string;
}

export interface CreateProjectInput {
  prompt: string;
  mode: AppMode;
  idempotencyKey: string;
}

export interface PlanPayload {
  projectId: string;
  revisionId: string;
  pages: string[];
  features: string[];
  style: string;
}

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; reason: string };

export const projectSummarySchema = z.array(
  z.object({
    id: z.string().min(1),
    title: z.string().min(1),
    mode: z.enum(["working", "visual"]),
    status: z.enum(["draft", "ready"]),
    updatedLabel: z.string(),
  })
);
