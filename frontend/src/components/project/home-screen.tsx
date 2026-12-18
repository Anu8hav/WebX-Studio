"use client";

import { useSyncExternalStore, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  Database,
  FilePenLine,
  Layers,
  LoaderCircle,
} from "lucide-react";
import { apiStatus, platformApi } from "@/lib/api/client";
import type { AppMode, ProjectSummary } from "@/lib/api/contracts";

const DRAFT_KEY = "site-studio:draft:v1";

const starters = [
  "A portfolio to showcase my work",
  "A feedback board for my team",
  "A coffee shop menu & catalog",
];

const draftListeners = new Set<() => void>();
let draftValue: string | null = null;
let draftRead = false;

function readDraft() {
  if (typeof window === "undefined") return null;
  if (!draftRead) {
    draftRead = true;
    try {
      draftValue = sessionStorage.getItem(DRAFT_KEY);
    } catch {
      draftValue = null;
    }
  }
  return draftValue;
}

function subscribeDraft(onChange: () => void) {
  draftListeners.add(onChange);
  const onStorage = (event: StorageEvent) => {
    if (event.key !== DRAFT_KEY) return;
    draftRead = false;
    draftValue = readDraft();
    onChange();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    draftListeners.delete(onChange);
    window.removeEventListener("storage", onStorage);
  };
}

function writeDraft(value: string) {
  draftValue = value;
  draftRead = true;
  try {
    sessionStorage.setItem(DRAFT_KEY, value);
  } catch {
    // Storage can be disabled; the in-memory draft still works for this session.
  }
  draftListeners.forEach((listener) => listener());
}

function parseDraft(value: string | null) {
  if (!value) return { prompt: "", mode: "working" as AppMode };
  try {
    const draft = JSON.parse(value) as { prompt?: unknown; mode?: unknown };
    return {
      prompt: typeof draft.prompt === "string" ? draft.prompt : "",
      mode: draft.mode === "working" || draft.mode === "visual" ? draft.mode : ("working" as AppMode),
    };
  } catch {
    return { prompt: "", mode: "working" as AppMode };
  }
}

const subscribeNoop = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;
const getDraftServerSnapshot = () => null;

export function HomeScreen() {
  const router = useRouter();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const savedDraft = useSyncExternalStore(subscribeDraft, readDraft, getDraftServerSnapshot);
  const hydrated = useSyncExternalStore(subscribeNoop, getClientSnapshot, getServerSnapshot);
  const saved = parseDraft(savedDraft);
  const [override, setOverride] = useState<{ prompt?: string; mode?: AppMode }>({});
  const prompt = override.prompt ?? saved.prompt;
  const mode = override.mode ?? saved.mode;
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectsState, setProjectsState] = useState<"loading" | "ready" | "unavailable">(
    apiStatus.connected ? "loading" : "unavailable"
  );

  useEffect(() => {
    if (!hydrated) return;
    writeDraft(JSON.stringify({ prompt, mode }));
  }, [prompt, mode, hydrated]);

  useEffect(() => {
    if (!apiStatus.connected) return;
    const controller = new AbortController();
    platformApi.listProjects(controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      if (result.ok) {
        setProjects(result.data);
        setProjectsState("ready");
      } else {
        setProjectsState("unavailable");
      }
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const node = textareaRef.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(node.scrollHeight, 240)}px`;
  }, [prompt]);

  const trimmed = prompt.trim();
  const tooShort = trimmed.length > 0 && trimmed.length < 10;
  const canSubmit = trimmed.length >= 10 && !submitting;

  async function handleBuild() {
    if (!canSubmit) return;
    setSubmitting(true);
    setSubmitError("");
    const result = await platformApi.createProject({
      prompt: trimmed,
      mode,
      idempotencyKey: crypto.randomUUID(),
    });
    if (result.ok) {
      const query = new URLSearchParams({ prompt: trimmed, mode });
      router.push(`/projects/${result.data.id}/plan?${query}`);
    } else {
      setSubmitError(result.reason);
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col justify-center gap-12 px-6 py-12">
      <section aria-labelledby="home-heading" className="flex flex-col items-center gap-6">
        <h1
          id="home-heading"
          className="text-center text-[32px] font-semibold leading-10 tracking-[-0.6px] text-foreground text-balance"
        >
          What would you like to make?
        </h1>

        <div className="w-full max-w-2xl rounded-xl border border-border bg-surface p-4">
          <label htmlFor="idea-prompt" className="sr-only">
            Describe your application idea
          </label>
          <textarea
            id="idea-prompt"
            ref={textareaRef}
            rows={3}
            value={prompt}
            onChange={(event) => setOverride((current) => ({ ...current, prompt: event.target.value }))}
            aria-invalid={tooShort}
            aria-describedby={tooShort ? "prompt-error" : undefined}
            placeholder="Describe your idea, like “a coffee shop website with a menu, about page, and online item management”"
            className="w-full resize-none border-0 bg-transparent p-0 text-base leading-6 text-foreground placeholder:text-muted focus:outline-none"
          />

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
            <div className="flex items-center gap-2">
              <div role="radiogroup" aria-label="Build mode" className="segmented">
                <button
                  type="button"
                  role="radio"
                  aria-checked={mode === "working"}
                  onClick={() => setOverride((current) => ({ ...current, mode: "working" }))}
                  className="segmented-item"
                >
                  <Database size={15} className="text-primary" aria-hidden="true" />
                  Working app
                </button>
                <button
                  type="button"
                  role="radio"
                  aria-checked={mode === "visual"}
                  onClick={() => setOverride((current) => ({ ...current, mode: "visual" }))}
                  className="segmented-item"
                >
                  <Layers size={15} aria-hidden="true" />
                  Visual mock-up
                </button>
              </div>
              <span className="hidden text-xs leading-4 text-muted sm:inline">
                {mode === "working"
                  ? "Includes frontend, API & database"
                  : "Simulated screens, no API or data"}
              </span>
            </div>

            <button
              type="button"
              onClick={handleBuild}
              disabled={!canSubmit}
              className="btn-primary"
            >
              {submitting ? <LoaderCircle size={16} className="animate-spin" aria-hidden="true" /> : null}
              Build
              {!submitting ? <ArrowRight size={16} aria-hidden="true" /> : null}
            </button>
          </div>
        </div>

        {tooShort ? (
          <p id="prompt-error" className="-mt-3 self-start text-xs leading-4 text-error">
            Add a little more detail so there is something to build.
          </p>
        ) : null}
        {submitError ? (
          <p role="alert" className="-mt-3 self-start text-xs leading-4 text-error">
            {submitError}
          </p>
        ) : null}

        <div className="flex w-full max-w-2xl flex-wrap items-center justify-center gap-2">
          {starters.map((starter) => (
            <button
              key={starter}
              type="button"
              onClick={() => {
                setOverride((current) => ({ ...current, prompt: starter }));
                textareaRef.current?.focus();
              }}
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-border bg-surface px-3 text-sm leading-5 text-foreground transition-colors hover:border-border-interactive"
            >
              <FilePenLine size={16} className="text-secondary" aria-hidden="true" />
              {starter}
            </button>
          ))}
        </div>
      </section>

      <section aria-labelledby="recent-heading" className="mx-auto flex w-full max-w-3xl flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 id="recent-heading" className="text-base font-semibold leading-6 text-foreground">
            Recent projects
          </h2>
          <Link href="/projects" className="text-sm font-medium leading-5 text-primary hover:underline">
            View all projects
          </Link>
        </div>

        {projectsState === "unavailable" ? (
          <div className="notice">
            <span className="mt-0.5 font-medium text-foreground">No projects yet</span>
            <span>{apiStatus.reason} Projects appear here once the workspace service is connected.</span>
          </div>
        ) : projectsState === "loading" ? (
          <div className="notice" role="status">Loading projects…</div>
        ) : projects.length === 0 ? (
          <div className="notice">No projects yet. Describe an app above to start one.</div>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {projects.map((project) => (
              <li key={project.id}>
                <Link
                  href={`/projects/${project.id}/workspace`}
                  className="flex h-full items-center gap-3 rounded-xl border border-border bg-surface p-3 transition-colors hover:border-border-interactive"
                >
                  <span className="flex size-12 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-secondary">
                    <Layers size={18} className="text-secondary" aria-hidden="true" />
                  </span>
                  <span className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="truncate text-base font-semibold leading-6 text-foreground">
                        {project.title}
                      </span>
                      <span className="inline-flex items-center gap-1 text-xs leading-4 text-success">
                        <CheckCircle2 size={14} aria-hidden="true" />
                        {project.status === "ready" ? "Ready" : "Draft"}
                      </span>
                    </span>
                    <span className="text-xs leading-4 text-muted tabular-nums">
                      {project.mode === "working" ? "Working app" : "Visual mock-up"} · {project.updatedLabel}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
