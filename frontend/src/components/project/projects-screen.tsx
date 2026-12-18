"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Layers, Search } from "lucide-react";
import { apiStatus, platformApi } from "@/lib/api/client";
import type { ProjectSummary } from "@/lib/api/contracts";

export function ProjectsScreen() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "unavailable">(
    apiStatus.connected ? "loading" : "unavailable"
  );
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!apiStatus.connected) return;
    const controller = new AbortController();
    platformApi.listProjects(controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      if (result.ok) {
        setProjects(result.data);
        setState("ready");
      } else {
        setState("unavailable");
      }
    });
    return () => controller.abort();
  }, []);

  const visible = projects.filter((project) =>
    project.title.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-[32px] font-semibold leading-10 tracking-[-0.6px] text-foreground">
            My projects
          </h1>
          <p className="text-sm leading-5 text-secondary">Everything you have started, in one place.</p>
        </div>
        <label className="relative flex items-center">
          <span className="sr-only">Search projects</span>
          <Search size={16} className="absolute left-3 text-muted" aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search projects"
            className="h-10 w-56 rounded-lg border border-border bg-surface pl-9 pr-3 text-sm leading-5 text-foreground placeholder:text-muted focus:border-border-interactive focus:outline-none"
          />
        </label>
      </div>

      {state === "unavailable" ? (
        <div className="notice">
          <span>{apiStatus.reason} No saved projects can be shown while it is disconnected.</span>
        </div>
      ) : state === "loading" ? (
        <div className="notice" role="status">Loading projects…</div>
      ) : visible.length === 0 ? (
        <div className="notice">
          {query.trim()
            ? "No projects match that search."
            : "No projects yet. Describe an app on the home screen to start one."}
        </div>
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {visible.map((project) => (
            <li key={project.id}>
              <Link
                href={`/projects/${project.id}/workspace`}
                className="flex h-full items-center gap-3 rounded-xl border border-border bg-surface p-4 transition-colors hover:border-border-interactive"
              >
                <span className="flex size-12 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-secondary">
                  <Layers size={18} className="text-secondary" aria-hidden="true" />
                </span>
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="truncate text-base font-semibold leading-6 text-foreground">
                    {project.title}
                  </span>
                  <span className="text-xs leading-4 text-muted tabular-nums">
                    {project.mode === "working" ? "Working app" : "Visual mock-up"} · {project.status} · {project.updatedLabel}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
