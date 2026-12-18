"use client";

import { useSyncExternalStore, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useTheme } from "next-themes";
import {
  ArrowLeft,
  ArrowUp,
  ChevronDown,
  Code2,
  Database,
  Folder,
  FolderOpen,
  Monitor,
  MonitorSmartphone,
  RefreshCw,
  Search,
  Smartphone,
  Tablet,
  X,
} from "lucide-react";
import { LogoMark } from "@/components/layout/site-header";
import { CodeEditor } from "@/components/workspace/code-editor";
import { apiStatus } from "@/lib/api/client";

type Mode = "preview" | "code";
type MobilePane = "chat" | "preview" | "code";
type Device = "desktop" | "tablet" | "mobile";
type Message = { id: number; role: "user" | "assistant"; text: string };
type FixtureFile = {
  path: string;
  language: "typescript" | "python" | "json" | "css" | "sql" | "plaintext";
  content: string;
};

const fixtureFiles: FixtureFile[] = [
  {
    path: "frontend/src/App.tsx",
    language: "typescript",
    content: `import { MenuPage } from "./pages/MenuPage";\n\nexport default function App() {\n  return <MenuPage />;\n}\n`,
  },
  {
    path: "frontend/src/pages/MenuPage.tsx",
    language: "typescript",
    content: `export interface MenuItem {\n  id: string;\n  name: string;\n  price: number;\n  category?: string;\n}\n\nexport function MenuPage() {\n  return <main>Menu</main>;\n}\n`,
  },
  {
    path: "backend/app/models.py",
    language: "python",
    content: `from sqlalchemy import Column, Integer, String, Numeric\n\nclass MenuItem(Base):\n    id = Column(Integer, primary_key=True)\n    name = Column(String, nullable=False)\n    price = Column(Numeric, nullable=False)\n`,
  },
  {
    path: "backend/app/routes/menu.py",
    language: "python",
    content: `@router.get("/api/menu-items")\ndef list_items():\n    return {"items": []}\n`,
  },
  {
    path: "backend/migrations/001_init.sql",
    language: "sql",
    content: `CREATE TABLE menu_items (\n  id SERIAL PRIMARY KEY,\n  name TEXT NOT NULL,\n  price NUMERIC NOT NULL CHECK (price > 0)\n);\n`,
  },
  {
    path: "tests/test_menu.py",
    language: "python",
    content: `def test_negative_price_is_rejected(client):\n    response = client.post("/api/menu-items", json={"price": -1})\n    assert response.status_code == 422\n`,
  },
];

const deviceWidth: Record<Device, string> = {
  desktop: "100%",
  tablet: "768px",
  mobile: "390px",
};

const subscribeNoop = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

function SamplePreview() {
  return (
    <div
      className="flex h-full flex-col overflow-auto"
      style={{ background: "#F7F6F2", color: "#232421", fontFamily: "var(--font-inter), sans-serif" }}
    >
      <div
        className="flex h-14 shrink-0 items-center justify-between px-6"
        style={{ borderBottom: "1px solid #DADDD5", background: "#FFFFFF" }}
      >
        <span className="text-base font-semibold">Riverside Coffee</span>
        <div className="flex items-center gap-4 text-sm">
          <span style={{ borderBottom: "2px solid #235A46" }}>Home</span>
          <span style={{ color: "#60645D" }}>Menu</span>
          <span style={{ color: "#60645D" }}>About</span>
          <span style={{ color: "#60645D" }}>Contact</span>
          <span className="rounded-lg px-3 py-1 text-xs text-white" style={{ background: "#235A46" }}>
            Manage Menu
          </span>
        </div>
      </div>
      <div
        className="flex min-h-[280px] flex-col justify-center gap-3 px-8 py-10"
        style={{ background: "#EFEEE9" }}
      >
        <h1 className="text-[40px] font-semibold leading-[44px] tracking-[-0.5px]">Riverside Coffee</h1>
        <p className="text-base leading-6">Coffee, food, and a welcoming space in your neighborhood.</p>
        <button type="button" className="w-fit rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "#235A46" }}>
          Explore Menu
        </button>
      </div>
      <div className="flex flex-col gap-3 p-6">
        <h2 className="text-base font-semibold">Today’s Menu Highlights</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {[
            ["Flat White", "$4.50", "Espresso & Milk"],
            ["Espresso", "$3.25", "Single Origin"],
            ["Cold Brew", "$4.75", "Iced Coffee"],
          ].map(([name, price, note]) => (
            <div key={name} className="flex flex-col gap-1 rounded-lg border border-[#DADDD5] bg-white p-3">
              <div className="flex items-center justify-between text-sm font-medium">
                <span>{name}</span><span className="tabular-nums" style={{ color: "#235A46" }}>{price}</span>
              </div>
              <span className="text-xs" style={{ color: "#6E716A" }}>{note}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function WorkspaceScreen() {
  const params = useParams<{ projectId: string }>();
  const searchParams = useSearchParams();
  const prompt = searchParams.get("prompt") ?? "A project idea";
  const { resolvedTheme } = useTheme();
  const mounted = useSyncExternalStore(subscribeNoop, getClientSnapshot, getServerSnapshot);
  const [mode, setMode] = useState<Mode>("preview");
  const [mobilePane, setMobilePane] = useState<MobilePane>("preview");
  const [device, setDevice] = useState<Device>("desktop");
  const [messages, setMessages] = useState<Message[]>([
    { id: 1, role: "user", text: prompt },
    {
      id: 2,
      role: "assistant",
      text: "This workspace shows interface samples. No build has run and nothing has been generated yet.",
    },
  ]);
  const [draft, setDraft] = useState("");
  const [panelMessage, setPanelMessage] = useState("");
  const [openFile, setOpenFile] = useState(fixtureFiles[1].path);
  const [buffers, setBuffers] = useState<Record<string, string>>(() =>
    Object.fromEntries(fixtureFiles.map((file) => [file.path, file.content]))
  );
  const [dirty, setDirty] = useState<Record<string, boolean>>({});
  const [tabs, setTabs] = useState<string[]>([fixtureFiles[1].path]);
  const [selection, setSelection] = useState<string | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages]);

  function sendMessage() {
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    setMessages((current) => [
      ...current,
      { id: Date.now(), role: "user", text },
      {
        id: Date.now() + 1,
        role: "assistant",
        text: apiStatus.connected
          ? "The workspace service is configured, but chat actions are not connected yet."
          : apiStatus.reason,
      },
    ]);
  }

  function selectFile(path: string) {
    setOpenFile(path);
    setTabs((current) => (current.includes(path) ? current : [...current, path]));
    setSelection(null);
    setMobilePane("code");
  }

  const activeFile = fixtureFiles.find((file) => file.path === openFile) ?? fixtureFiles[0];
  const dirtyCount = Object.values(dirty).filter(Boolean).length;
  const chatVisible = mobilePane === "chat";

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border bg-background px-4">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/projects" aria-label="Back to My projects" className="btn-icon">
            <ArrowLeft size={18} aria-hidden="true" />
          </Link>
          <div className="flex min-w-0 items-center gap-2">
            <LogoMark size={20} />
            <span className="truncate text-base font-semibold leading-6 text-foreground">Untitled project</span>
          </div>
          <span className="status-chip hidden sm:inline-flex">
            <Database size={14} aria-hidden="true" />
            {dirtyCount > 0 ? `${dirtyCount} unsaved edit${dirtyCount > 1 ? "s" : ""}` : "Sample files · not built"}
          </span>
        </div>

        <div className="flex items-center gap-3">
          <div role="tablist" aria-label="Workspace mode" className="segmented">
            {(["preview", "code"] as const).map((item) => (
              <button
                key={item}
                type="button"
                role="tab"
                aria-selected={mode === item}
                onClick={() => {
                  setMode(item);
                  setMobilePane(item);
                }}
                className="segmented-item px-4"
              >
                {item === "preview" ? "Preview" : "Code"}
              </button>
            ))}
          </div>
          <nav aria-label="Project views" className="hidden items-center gap-4 lg:flex">
            <Link href={`/projects/${params.projectId}/plan`} className="text-sm font-medium text-secondary hover:text-foreground">Plan</Link>
            <button type="button" onClick={() => setPanelMessage("Change review needs an approved candidate from the build service.")} className="text-sm font-medium text-secondary hover:text-foreground">Changes</button>
            <button type="button" onClick={() => setPanelMessage("Revision history is stored by the workspace service.")} className="text-sm font-medium text-secondary hover:text-foreground">History</button>
            <button type="button" onClick={() => setPanelMessage("Build details come from an actual build run.")} className="text-sm font-medium text-secondary hover:text-foreground">Build details</button>
          </nav>
        </div>

        <div className="flex items-center gap-2">
          {mode === "preview" ? (
            <div role="group" aria-label="Preview viewport" className="hidden rounded-lg border border-border bg-surface p-1 md:flex">
              {([
                ["desktop", Monitor, "Desktop viewport"],
                ["tablet", Tablet, "Tablet viewport"],
                ["mobile", Smartphone, "Mobile viewport"],
              ] as const).map(([value, Icon, label]) => (
                <button
                  key={value}
                  type="button"
                  aria-label={label}
                  aria-pressed={device === value}
                  onClick={() => setDevice(value)}
                  className={`flex size-7 items-center justify-center rounded-sm ${device === value ? "bg-surface-secondary text-foreground" : "text-secondary hover:text-foreground"}`}
                >
                  <Icon size={16} aria-hidden="true" />
                </button>
              ))}
            </div>
          ) : null}
          <button type="button" aria-label="Refresh preview" className="btn-icon hidden sm:inline-flex" onClick={() => setPanelMessage("Preview refresh needs a build service response.")}>
            <RefreshCw size={18} aria-hidden="true" />
          </button>
          {mode === "code" ? (
            <button
              type="button"
              className="btn-secondary hidden h-9 sm:inline-flex"
              disabled={!apiStatus.connected}
              title={apiStatus.reason}
              onClick={() => setPanelMessage("Saving requires the workspace service and an expected revision.")}
            >
              Save
            </button>
          ) : null}
          <button
            type="button"
            aria-label="Export app"
            className="btn-primary h-9"
            disabled={!apiStatus.connected || dirtyCount > 0}
            title={dirtyCount > 0 ? "Save your edits before exporting." : apiStatus.reason || "Export requires an approved, verified revision."}
            onClick={() => setPanelMessage("Export requires a passing, approved revision from the build service.")}
          >
            <span className="hidden sm:inline">Export app</span>
            <span className="sm:hidden">Export</span>
          </button>
          <div className="relative lg:hidden">
            <button type="button" aria-label="More project views" aria-expanded={moreOpen} onClick={() => setMoreOpen((value) => !value)} className="btn-icon">
              <ChevronDown size={18} aria-hidden="true" />
            </button>
            {moreOpen ? (
              <div className="absolute right-0 top-10 z-20 w-48 rounded-xl border border-border bg-surface-elevated p-2 shadow-lg">
                <Link href={`/projects/${params.projectId}/plan`} className="block rounded-lg px-2 py-2 text-sm hover:bg-surface-secondary">Plan</Link>
                <button type="button" onClick={() => { setPanelMessage("Change review needs an approved candidate."); setMoreOpen(false); }} className="block w-full rounded-lg px-2 py-2 text-left text-sm hover:bg-surface-secondary">Changes</button>
                <button type="button" onClick={() => { setPanelMessage("Revision history is stored by the workspace service."); setMoreOpen(false); }} className="block w-full rounded-lg px-2 py-2 text-left text-sm hover:bg-surface-secondary">History</button>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <div className="flex shrink-0 items-center justify-center gap-2 border-b border-border bg-background p-2 lg:hidden">
        {(["chat", "preview", "code"] as const).map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setMobilePane(item)}
            aria-pressed={mobilePane === item}
            className={`rounded-lg px-3 py-1 text-sm font-medium ${mobilePane === item ? "bg-selected text-selected-foreground" : "text-secondary"}`}
          >
            {item === "chat" ? "Chat" : item === "preview" ? "Preview" : "Code"}
          </button>
        ))}
      </div>

      {panelMessage ? (
        <div className="flex items-center justify-between gap-3 border-b border-border bg-surface-secondary px-4 py-2 text-xs leading-4 text-secondary">
          <span role="status">{panelMessage}</span>
          <button type="button" aria-label="Dismiss message" onClick={() => setPanelMessage("")} className="text-secondary hover:text-foreground">
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      ) : null}

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside
          aria-label="AI assistant conversation"
          className={`${chatVisible ? "flex" : "hidden"} w-full min-h-0 flex-col justify-between gap-4 border-b border-border bg-background p-4 lg:flex lg:w-[360px] lg:shrink-0 lg:border-b-0 lg:border-r ${mode === "code" ? "lg:w-[340px]" : ""}`}
        >
          <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-auto">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-[0.1px] text-muted">Assistant</span>
              <span className="text-xs text-muted">No run active</span>
            </div>
            {messages.map((message) => (
              <div key={message.id} className="flex flex-col gap-1">
                <span className="text-xs font-medium text-muted">{message.role === "user" ? "You" : "Site Studio"}</span>
                <div className={`rounded-xl px-3 py-2 text-sm leading-5 ${message.role === "user" ? "bg-selected text-selected-foreground" : "border border-border bg-surface text-foreground"}`}>
                  {message.text}
                </div>
              </div>
            ))}
            {selection ? (
              <div className="flex items-center gap-1 self-start rounded-lg bg-selected px-2 py-1 font-mono text-xs text-selected-foreground">
                <Code2 size={14} aria-hidden="true" />
                {activeFile.path.split("/").pop()}:{selection}
              </div>
            ) : null}
            <div ref={chatEndRef} />
          </div>
          <div className="flex items-center gap-2 rounded-xl border border-border bg-surface p-2">
            <label htmlFor="chat-input" className="sr-only">Ask for a change</label>
            <input
              id="chat-input"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") sendMessage();
              }}
              placeholder="Ask for a change"
              className="min-w-0 flex-1 border-0 bg-transparent px-2 py-1 text-sm leading-5 text-foreground placeholder:text-muted focus:outline-none"
            />
            <button type="button" aria-label="Send message" onClick={sendMessage} className="btn-icon size-8 bg-primary text-primary-foreground hover:bg-primary-hover hover:text-primary-foreground">
              <ArrowUp size={16} aria-hidden="true" />
            </button>
          </div>
        </aside>

        {mode === "preview" ? (
          <main className={`${mobilePane === "preview" ? "flex" : "hidden"} min-h-0 flex-1 flex-col gap-3 bg-surface-secondary p-4 lg:flex`}>
            <div className="flex items-center justify-between gap-2 text-xs leading-4 text-secondary">
              <span>Interface preview · sample content, not a generated build</span>
              <MonitorSmartphone size={16} aria-hidden="true" />
            </div>
            <div className="mx-auto min-h-0 w-full flex-1" style={{ maxWidth: deviceWidth[device] }}>
              <div className="h-full overflow-auto rounded-xl border border-border bg-surface">
                <SamplePreview />
              </div>
            </div>
          </main>
        ) : (
          <div className={`${mobilePane === "code" ? "flex" : "hidden"} min-h-0 min-w-0 flex-1 flex-col bg-surface lg:flex`}>
            <div className="flex h-10 shrink-0 items-center gap-1 overflow-x-auto border-b border-border bg-background px-2">
              {tabs.map((path) => (
                <div
                  key={path}
                  className={`flex h-8 shrink-0 items-center rounded-t pr-1 ${openFile === path ? "bg-code-bg text-foreground" : "text-secondary hover:bg-surface-secondary"}`}
                >
                  <button
                    type="button"
                    onClick={() => setOpenFile(path)}
                    className="flex h-8 items-center gap-2 px-3 font-mono text-xs"
                  >
                    {dirty[path] ? <span className="size-1.5 rounded-full bg-warning" aria-label="Unsaved" /> : null}
                    {path.split("/").pop()}
                  </button>
                  <button
                    type="button"
                    aria-label={`Close ${path}`}
                    onClick={() => setTabs((current) => current.filter((entry) => entry !== path))}
                    className="flex size-6 items-center justify-center rounded-sm text-muted hover:text-foreground"
                  >
                    <X size={12} aria-hidden="true" />
                  </button>
                </div>
              ))}
            </div>
            <div className="shrink-0 border-b border-border bg-background px-4 py-2 sm:hidden">
              <label htmlFor="sample-file-picker" className="sr-only">Choose a sample file</label>
              <select
                id="sample-file-picker"
                aria-label="Choose a sample file"
                value={openFile}
                onChange={(event) => selectFile(event.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-surface px-3 font-mono text-xs text-foreground focus:border-border-interactive focus:outline-none"
              >
                {fixtureFiles.map((file) => (
                  <option key={file.path} value={file.path}>{file.path}</option>
                ))}
              </select>
            </div>
            <div className="flex h-8 shrink-0 items-center justify-between border-b border-border bg-code-bg px-4 font-mono text-xs text-muted">
              <span>{openFile}</span>
              <span>{dirty[openFile] ? "Unsaved" : "Sample file"}</span>
            </div>
            <div className="flex min-h-0 flex-1">
              <aside aria-label="File explorer" className="hidden w-[220px] shrink-0 flex-col gap-2 border-r border-border bg-background p-3 sm:flex">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-secondary">Files</span>
                  <Search size={16} className="text-muted" aria-hidden="true" />
                </div>
                <nav aria-label="Source tree" className="flex flex-col font-mono text-xs">
                  <div className="flex items-center gap-1 py-1 text-foreground"><FolderOpen size={16} className="text-secondary" aria-hidden="true" />Sample project</div>
                  {fixtureFiles.map((file) => (
                    <button
                      key={file.path}
                      type="button"
                      onClick={() => selectFile(file.path)}
                      aria-current={openFile === file.path ? "page" : undefined}
                      className={`truncate py-1 pl-6 text-left ${openFile === file.path ? "rounded-sm bg-selected text-selected-foreground" : "text-secondary hover:text-foreground"}`}
                    >
                      {file.path.split("/").pop()}
                    </button>
                  ))}
                  <div className="flex items-center gap-1 py-1 text-secondary"><Folder size={16} aria-hidden="true" />Generated files unavailable</div>
                </nav>
              </aside>
              <main className="min-h-0 min-w-0 flex-1 bg-code-bg">
                <CodeEditor
                  path={`file:///${params.projectId}/${openFile}`}
                  value={buffers[openFile]}
                  language={activeFile.language}
                  theme={mounted && resolvedTheme === "dark" ? "dark" : "light"}
                  onChange={(value) => {
                    setBuffers((current) => ({ ...current, [openFile]: value }));
                    setDirty((current) => ({ ...current, [openFile]: true }));
                  }}
                  onSelectionChange={setSelection}
                />
              </main>
            </div>
            <footer className="h-9 shrink-0 border-t border-border bg-background px-4">
              <button type="button" onClick={() => setDiagnosticsOpen((value) => !value)} aria-expanded={diagnosticsOpen} className="flex h-full w-full items-center justify-between text-xs text-secondary">
                <span className="flex items-center gap-4">
                  <span>Problems — not checked</span>
                  <span>Build output — not run</span>
                  <span>Tests — not run</span>
                  <span>Terminal — unavailable</span>
                </span>
                <ChevronDown size={16} className={diagnosticsOpen ? "rotate-180" : ""} aria-hidden="true" />
              </button>
            </footer>
            {diagnosticsOpen ? (
              <div className="border-t border-border bg-background px-4 py-3 text-xs leading-5 text-secondary" role="status">
                No diagnostics are available because no build has been run by the workspace service.
              </div>
            ) : null}
          </div>
        )}
      </div>
    </div>
  );
}
