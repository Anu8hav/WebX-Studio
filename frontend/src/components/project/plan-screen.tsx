"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  Check,
  ChevronDown,
  Code2,
  Database,
  FileText,
  LoaderCircle,
  Pencil,
  SlidersHorizontal,
} from "lucide-react";
import { apiStatus, platformApi } from "@/lib/api/client";
import type { AppMode } from "@/lib/api/contracts";

type Item = { id: string; label: string; note?: string; enabled: boolean };

const starterPages: Item[] = [
  { id: "home", label: "Home", enabled: true },
  { id: "menu", label: "Menu", enabled: true },
  { id: "about", label: "About", enabled: true },
  { id: "contact", label: "Contact", enabled: true },
  { id: "manage", label: "Manage Menu", enabled: true },
];

const starterFeatures: Item[] = [
  {
    id: "items",
    label: "Menu items",
    note: "Name & price required · Category optional",
    enabled: true,
  },
  { id: "filter", label: "Filter menu by category", enabled: true },
  { id: "crud", label: "Add, edit & remove items", enabled: true },
  {
    id: "checks",
    label: "5 acceptance checks",
    note: "Persistence, CRUD & positive price check",
    enabled: true,
  },
];

const styles = ["Warm & natural", "Modern & clean", "Bold & editorial"];

function ItemList({
  items,
  onChange,
  editMode,
  label,
}: {
  items: Item[];
  onChange: (items: Item[]) => void;
  editMode: boolean;
  label: string;
}) {
  return (
    <ul className="flex flex-col divide-y divide-border">
      {items.map((item) => (
        <li key={item.id} className="flex items-center justify-between gap-3 py-2">
          <div className="flex min-w-0 items-start gap-3">
            <button
              type="button"
              role="checkbox"
              aria-checked={item.enabled}
              aria-label={`Include ${item.label}`}
              onClick={() =>
                onChange(items.map((entry) => (entry.id === item.id ? { ...entry, enabled: !entry.enabled } : entry)))
              }
              className="mt-0.5 flex size-[18px] shrink-0 items-center justify-center rounded-sm border border-border-interactive text-primary"
            >
              {item.enabled ? <Check size={14} aria-hidden="true" /> : null}
            </button>
            <div className="flex min-w-0 flex-col">
              {editMode ? (
                <input
                  aria-label={`Edit ${label.toLowerCase()} name`}
                  value={item.label}
                  onChange={(event) =>
                    onChange(
                      items.map((entry) =>
                        entry.id === item.id ? { ...entry, label: event.target.value } : entry
                      )
                    )
                  }
                  className="w-full rounded-sm border border-border bg-background px-2 py-1 text-sm leading-5 text-foreground focus:border-border-interactive focus:outline-none"
                />
              ) : (
                <span className="text-sm leading-5 text-foreground">{item.label}</span>
              )}
              {item.note ? <span className="text-xs leading-4 text-muted">{item.note}</span> : null}
            </div>
          </div>
          {editMode ? (
            <Pencil size={14} className="shrink-0 text-muted" aria-hidden="true" />
          ) : null}
        </li>
      ))}
    </ul>
  );
}

export function PlanScreen() {
  const params = useParams<{ projectId: string }>();
  const searchParams = useSearchParams();
  const prompt = searchParams.get("prompt") ?? "";
  const mode: AppMode = searchParams.get("mode") === "visual" ? "visual" : "working";

  const [pages, setPages] = useState(starterPages);
  const [features, setFeatures] = useState(starterFeatures);
  const [style, setStyle] = useState(styles[0]);
  const [editMode, setEditMode] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");

  async function handleApprove() {
    setSubmitting(true);
    setMessage("");
    const result = await platformApi.approvePlan({
      projectId: params.projectId,
      revisionId: "sample-revision",
      pages: pages.filter((item) => item.enabled).map((item) => item.label),
      features: features.filter((item) => item.enabled).map((item) => item.label),
      style,
    });
    setSubmitting(false);
    setMessage(result.ok ? "Plan approved. Building has started." : result.reason);
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-8">
      <div className="flex items-center justify-between gap-4">
        <Link
          href="/"
          className="inline-flex items-center gap-1 text-sm font-medium leading-5 text-secondary transition-colors hover:text-foreground"
        >
          <ArrowLeft size={18} aria-hidden="true" />
          Back
        </Link>
        <div className="flex flex-col items-center gap-1">
          <span className="text-xs leading-4 text-secondary tabular-nums">2 of 3 · Review plan</span>
          <div className="h-1.5 w-28 overflow-hidden rounded-full bg-surface-secondary">
            <div className="h-full w-2/3 rounded-full bg-primary" />
          </div>
        </div>
        <span className="status-chip">
          <Database size={14} aria-hidden="true" />
          {mode === "working" ? "Working app" : "Visual mock-up"}
        </span>
      </div>

      <div className="notice">
        <span className="mt-0.5 font-medium text-foreground">Interface preview · sample plan</span>
        <span>This plan is an example for the interface only. It is not saved to a project until the workspace service is connected.</span>
      </div>

      <header className="flex flex-col items-center gap-1 text-center">
        <h1 className="text-[32px] font-semibold leading-10 tracking-[-0.6px] text-foreground text-balance">
          Here’s a plan for your app
        </h1>
        <p className="max-w-xl text-sm leading-5 text-secondary text-pretty">
          {prompt
            ? `${prompt.charAt(0).toUpperCase()}${prompt.slice(1)} — shown here with an illustrative plan.`
            : "A warm coffee shop website with public pages and persistent menu management."}
        </p>
      </header>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <section aria-labelledby="pages-heading" className="panel flex flex-col gap-3 p-5">
          <div className="flex items-center gap-2">
            <FileText size={18} className="text-primary" aria-hidden="true" />
            <h2 id="pages-heading" className="text-base font-semibold leading-6 text-foreground">
              Pages
            </h2>
          </div>
          <ItemList items={pages} onChange={setPages} editMode={editMode} label="Page" />
        </section>

        <section aria-labelledby="features-heading" className="panel flex flex-col gap-3 p-5">
          <div className="flex items-center gap-2">
            <SlidersHorizontal size={18} className="text-primary" aria-hidden="true" />
            <h2 id="features-heading" className="text-base font-semibold leading-6 text-foreground">
              Features & data
            </h2>
          </div>
          <ItemList items={features} onChange={setFeatures} editMode={editMode} label="Feature" />
        </section>
      </div>

      <details className="panel px-5 py-3">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3">
          <span className="flex flex-wrap items-center gap-2">
            <Code2 size={18} className="text-secondary" aria-hidden="true" />
            <span className="text-sm font-medium leading-5 text-foreground">Technical contract</span>
            <span className="font-mono text-xs leading-4 text-muted">
              MenuItem schema · 4 API endpoints · 5 tests
            </span>
          </span>
          <ChevronDown size={16} className="text-primary" aria-hidden="true" />
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-4 border-t border-border pt-3 text-sm leading-5 text-secondary sm:grid-cols-3">
          <div>
            <p className="font-medium text-foreground">Fields</p>
            <p className="font-mono text-xs leading-4">name: required · price: required &gt; 0 · category: optional</p>
          </div>
          <div>
            <p className="font-medium text-foreground">API operations</p>
            <p className="font-mono text-xs leading-4">list · create · update · delete</p>
          </div>
          <div>
            <p className="font-medium text-foreground">Acceptance checks</p>
            <p className="font-mono text-xs leading-4">persistence · CRUD · filtering · positive price</p>
          </div>
        </div>
      </details>

      <section aria-labelledby="style-heading" className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="style-heading" className="text-sm font-medium leading-5 text-foreground">
          Choose a style
        </h2>
        <div role="radiogroup" aria-label="Visual style" className="flex flex-wrap items-center gap-3">
          {styles.map((option) => (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={style === option}
              onClick={() => setStyle(option)}
              className={`inline-flex h-11 items-center gap-2 rounded-lg border px-3 text-sm font-medium leading-5 ${
                style === option
                  ? "border-primary bg-selected text-selected-foreground"
                  : "border-border bg-surface text-foreground hover:border-border-interactive"
              }`}
            >
              {style === option ? <Check size={18} aria-hidden="true" /> : null}
              {option}
            </button>
          ))}
        </div>
      </section>

      <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
        <button type="button" onClick={handleApprove} disabled={submitting} className="btn-primary">
          {submitting ? <LoaderCircle size={16} className="animate-spin" aria-hidden="true" /> : null}
          Start building
        </button>
        <button type="button" onClick={() => setEditMode((value) => !value)} className="btn-secondary">
          {editMode ? "Done editing" : "Edit plan"}
        </button>
      </div>
      {message ? <p role="status" className="text-center text-xs leading-4 text-secondary">{message}</p> : null}
      {!apiStatus.connected ? (
        <p className="text-center text-xs leading-4 text-muted">
          Approval needs the workspace service: {apiStatus.reason}
        </p>
      ) : null}
    </main>
  );
}
