import dotenv from "dotenv";

dotenv.config();

export interface Settings {
  appEnv: string;
  appHost: string;
  appPort: number;
  apiKey: string;
  ollamaBaseUrl: string;
  ollamaModel: string;
  ollamaApiKey: string;
  ollamaThink: boolean;
  ollamaNumCtx: number;
  modelTimeoutSeconds: number;
  maxRepairs: number;
  maxRunsPerProcess: number;
  maxRunDurationSeconds: number;
}

function parseBool(value: string | undefined, fallback: boolean): boolean {
  if (!value) return fallback;
  return ["1", "true", "yes", "on"].includes(value.trim().toLowerCase());
}

export function loadSettings(): Settings {
  const port = Number(process.env.PORT ?? process.env.APP_PORT ?? "3000");
  const maxRepairsRaw = Number(process.env.MAX_REPAIRS ?? "1");
  const maxRunsRaw = Number(process.env.MAX_RUNS_PER_PROCESS ?? "4");
  const maxDurationRaw = Number(process.env.MAX_RUN_DURATION_SECONDS ?? "900");
  const timeoutRaw = Number(process.env.MODEL_TIMEOUT_SECONDS ?? "180");
  const numCtxRaw = Number(process.env.OLLAMA_NUM_CTX ?? "16384");

  return {
    appEnv: process.env.APP_ENV ?? "development",
    appHost: process.env.APP_HOST ?? "0.0.0.0",
    appPort: Number.isFinite(port) && port > 0 ? port : 3000,
    apiKey: process.env.API_KEY ?? "",
    ollamaBaseUrl: (process.env.OLLAMA_BASE_URL ?? "").trim().replace(/\/+$/, "") || "http://localhost:11434",
    ollamaModel: process.env.OLLAMA_MODEL ?? "qwen2.5-coder:7b",
    ollamaApiKey: process.env.OLLAMA_API_KEY ?? "",
    ollamaThink: parseBool(process.env.OLLAMA_THINK, false),
    ollamaNumCtx: Number.isFinite(numCtxRaw) && numCtxRaw >= 2048 ? Math.trunc(numCtxRaw) : 16384,
    modelTimeoutSeconds: Number.isFinite(timeoutRaw) && timeoutRaw > 0 ? timeoutRaw : 180,
    maxRepairs: Math.min(2, Math.max(0, Number.isFinite(maxRepairsRaw) ? Math.trunc(maxRepairsRaw) : 1)),
    maxRunsPerProcess: Math.max(1, Number.isFinite(maxRunsRaw) ? Math.trunc(maxRunsRaw) : 4),
    maxRunDurationSeconds: Math.max(1, Number.isFinite(maxDurationRaw) ? Math.trunc(maxDurationRaw) : 900),
  };
}
