"use client";

import { useEffect, useCallback, useRef, useState, useSyncExternalStore } from "react";
import dynamic from "next/dynamic";
import {
  Accessibility,
  Contrast,
  ArrowRight,
  Bot,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Code2,
  Download,
  ExternalLink,
  Eye,
  FileCode2,
  Folder,
  FolderTree,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Layers,
  type LucideIcon,
  Maximize2,
  Minimize2,
  Minus,
  Monitor,
  PanelLeft,
  Plus,
  RotateCcw,
  Rocket,
  Search,
  Send,
  Settings,
  Smartphone,
  StretchHorizontal,
  X,
} from "lucide-react";
import { dto, type Session } from "@/lib/api/workspace";
import { useWorkspace } from "./useWorkspace";
import SiteHeader from "./SiteHeader";
import { siteLinks, type SitePage } from "./siteNavigation";
import { createZipBlob, downloadBlob, slugifyProjectName } from "@/lib/download-project";

/* Monaco is loaded client-only (it touches browser globals) and lazily, so the
   editor bundle is fetched only when the workspace first renders. The loading
   fallback mirrors the WebX source's Suspense placeholder. */
const Editor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => <p className="editor-loading" role="status">Loading editor…</p>,
});

type View = "welcome" | "projects" | "new-project" | "workspace" | "preview" | "settings";

const FONT_SCALE_LEVELS = [85, 90, 100, 110, 125, 150, 200] as const;
const FONT_SCALE_KEY = "site-studio-font-scale";
const HIGH_CONTRAST_KEY = "site-studio-high-contrast";
const WIDE_SPACING_KEY = "site-studio-wide-spacing";

const navItems: { id: View; label: string; icon: LucideIcon }[] = [
  { id: "projects", label: "Projects", icon: LayoutDashboard },
  { id: "new-project", label: "New project", icon: Plus },
];

function subscribeFontScale(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-font-scale"] });
  return () => observer.disconnect();
}
const getFontScale = () => FONT_SCALE_LEVELS.find((level) => String(level) === document.documentElement.dataset.fontScale) ?? 100;
const getServerFontScale = (): (typeof FONT_SCALE_LEVELS)[number] => 100;
function subscribeAccessibility(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-high-contrast", "data-wide-spacing"] });
  return () => observer.disconnect();
}
const getHighContrast = () => document.documentElement.dataset.highContrast === "true";
const getWideSpacing = () => document.documentElement.dataset.wideSpacing === "true";
const getServerPreference = () => false;

const monoFontFallback = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace';

function getMonoFontFamily() {
  if (typeof window === "undefined") return monoFontFallback;
  const token = getComputedStyle(document.documentElement).getPropertyValue("--mono").trim();
  return token || monoFontFallback;
}

function subscribeTheme(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

const getDarkTheme = () => document.documentElement.dataset.theme === "dark";
const getServerTheme = () => false;

export default function WebxApp({ initialProject, initialProjects = false }: { initialProject?: string; initialProjects?: boolean }) {
  const [session, setSession] = useState<Session | null>(null);
  const [intent, setIntent] = useState<View>(initialProject || initialProjects ? "projects" : "welcome");
  const [notice, setNotice] = useState("");
  const expire = useCallback(() => { setNotice("Your session expired. Sign in again."); setSession(null); }, []);
  useEffect(() => {
    if (!session) return;
    const timer = setTimeout(expire, session.expires_in * 1000);
    return () => clearTimeout(timer);
  }, [session, expire]);
  return <Studio key={session?.access_token ?? "guest"} {...{session, setSession, intent, setIntent, notice, setNotice, expire, initialProject}} />;
}

function Studio({ session, setSession, intent, setIntent, notice, setNotice, expire, initialProject }: {
  session: Session | null; setSession: (s: Session | null) => void; intent: View; setIntent: (v: View) => void;
  notice: string; setNotice: (s: string) => void; expire: () => void; initialProject?: string;
}) {
  const [view, updateView] = useState<View>(intent);
  // Initialized to "home" so server and client renders agree during hydration;
  // the mount effect below adopts any deep-linked hash (e.g. #templates).
  const [sitePage, setSitePage] = useState<SitePage>("home");
  // Subscribe to the pre-paint theme without writing a server default to storage.
  const dark = useSyncExternalStore(subscribeTheme, getDarkTheme, getServerTheme);
  const toggleTheme = () => {
    const theme = getDarkTheme() ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content",
      theme === "dark" ? "#14111f" : "#fff8ec");
    try {
      localStorage.setItem("site-studio-theme", theme);
    } catch { /* Keep the toggle usable when storage is unavailable. */ }
  };

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [projectTitle, setProjectTitle] = useState("");
  const [demoMode, setDemoMode] = useState(false);
  const [search, setSearch] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const [actionError, setActionError] = useState("");
  const [feedback, setFeedback] = useState("");
  const studio = useWorkspace(session, expire, view === "preview");
  const projectName = studio.project?.name ?? "";
  const fixtureProject = studio.project?.description?.startsWith("[WEBX_DEMO_QUICKNOTES_V1] ") ?? false;
  const wsId = workspaceId || studio.workspaces.data?.[0]?.id || "";
  const files = studio.files;
  const [selectedFile, setActiveFile] = useState("");
  const activeFile = Object.hasOwn(files,selectedFile) ? selectedFile : Object.keys(files)[0] ?? "";
  const code = files[activeFile] ?? "";
  const [terminalTab, setTerminalTab] = useState("Output");
  const [previewDevice, setPreviewDevice] = useState<"desktop" | "mobile">("desktop");
  const [showFilesPanel, setShowFilesPanel] = useState(false);
  const [previewMaximized, setPreviewMaximized] = useState(false);
  const fontScale = useSyncExternalStore(subscribeFontScale, getFontScale, getServerFontScale);
  const highContrast = useSyncExternalStore(subscribeAccessibility, getHighContrast, getServerPreference);
  const wideSpacing = useSyncExternalStore(subscribeAccessibility, getWideSpacing, getServerPreference);
  const [showAccessibility, setShowAccessibility] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [toast, setToast] = useState("");
  const accessibilityRef = useRef<HTMLDivElement>(null);
  const accessibilityButton = useRef<HTMLButtonElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);
  const sidebarButton = useRef<HTMLButtonElement>(null);
  const closeSidebar = () => {
    setMobileSidebarOpen(false);
  };
  const setView = (next: View) => {
    if (next !== "workspace" && next !== "preview") {
      setShowFilesPanel(false);
      setPreviewMaximized(false);
      setShowAccessibility(false);
    }
    setMobileSidebarOpen(false);
    setActionError("");
    updateView(next);
    document.getElementById("main-content")?.focus();
  };

  useEffect(() => {
    const syncPage = () => {
      if (window.location.hash === "#main-content") return;
      setSitePage(siteLinks.find(({ id }) => `#${id}` === window.location.hash)?.id ?? "home");
      setShowFilesPanel(false);
      setPreviewMaximized(false);
      setShowAccessibility(false);
      setMobileSidebarOpen(false);
      updateView("welcome");
    };
    if (window.location.hash) syncPage();
    window.addEventListener("hashchange", syncPage);
    return () => window.removeEventListener("hashchange", syncPage);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(""), 2600);
    return () => window.clearTimeout(id);
  }, [toast]);

  useEffect(() => {
    if (!showAccessibility) return;
    accessibilityRef.current?.querySelector<HTMLButtonElement>("#accessibility-panel button:not(:disabled)")?.focus();
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !accessibilityRef.current?.contains(event.target)) {
        setShowAccessibility(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setShowAccessibility(false);
        accessibilityButton.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [showAccessibility]);

  useEffect(() => {
    if (!mobileSidebarOpen) return;
    const opener = sidebarButton.current;
    sidebarRef.current?.querySelector<HTMLButtonElement>(".sidebar-mobile-close")?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileSidebarOpen(false);
      }
      if (event.key !== "Tab") return;
      const buttons = Array.from(sidebarRef.current?.querySelectorAll<HTMLButtonElement>("button") ?? [])
        .filter((button) => button.getClientRects().length > 0);
      const first = buttons[0];
      const last = buttons[buttons.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      // Restore focus after React removes inert from the workspace.
      if (opener?.isConnected) opener.focus();
      else document.getElementById("main-content")?.focus();
    };
  }, [mobileSidebarOpen]);

  useEffect(() => {
    const closeMobileSidebar = () => {
      if (window.innerWidth > 860) setMobileSidebarOpen(false);
    };
    window.addEventListener("resize", closeMobileSidebar);
    return () => window.removeEventListener("resize", closeMobileSidebar);
  }, []);

  const filteredProjects = (studio.projects.data ?? []).filter(p => p.workspace_id === wsId && (showArchived || p.status !== "archived") &&
    (p.name + " " + (p.description ?? "")).toLowerCase().includes(search.toLowerCase()));
  const showToast = (message: string) => setToast(message);
  async function act(work: () => Promise<void>) {
    if (sending.current) return;
    sending.current = true; setBusy(true); setActionError("");
    try { await work(); }
    catch (e) { setActionError(e instanceof Error ? e.message : "Workspace request failed."); }
    finally { sending.current = false; setBusy(false); }
  }
  const openProject = (id: string) => act(async () => {
    await studio.open(id); setPrompt(""); setFeedback(""); setView("workspace");
    await studio.projects.refetch();
  });
  const deleteProject = (project: { id: string; name: string }) => {
    if (sending.current) return;
    if (!window.confirm(`Permanent deletion is unavailable. Archive “${project.name}” instead? Source and application databases are kept. You can reopen it from archived projects.`)) return;
    void act(async () => {
      await studio.api("/projects/" + project.id + "/archive", dto.reopened, "POST");
      showToast("Project archived.");
      const refreshed = await studio.projects.refetch();
      if (refreshed.isError) throw new Error("Project archived, but the list could not refresh. Reload the page to update projects.");
    });
  };
  const createProject = () => act(async () => {
    const description = demoMode ? "[WEBX_DEMO_QUICKNOTES_V1] QuickNotes deterministic fixture demo. No AI inference. Vue/FastAPI/PostgreSQL-ready source; Daytona preview uses isolated SQLite." : prompt.trim();
    if (description.length < 10 || !projectTitle.trim()) throw new Error("Enter a project name and a brief of at least 10 characters.");
    const p = await studio.api("/projects",dto.project,"POST",{ workspace_id: wsId, name: demoMode ? "QuickNotes — Demo fixture" : projectTitle.trim(),
      description: description.slice(0,1000), framework: "vue-fastapi-postgres" },true);
    studio.setProject(p); studio.setRunId(""); setView("workspace");
    await studio.projects.refetch();
    await studio.start(p,description); setPrompt("");
  });
  const sendPrompt = () => act(async () => {
    if (fixtureProject) throw new Error("This is a fixed Demo Mode fixture. Create a new project in Live AI mode for custom changes.");
    if (studio.project) { await studio.start(studio.project,prompt); setPrompt(""); setFeedback(""); }
  });
  const logout = () => act(async () => {
    await studio.api("/auth/logout",dto.ok,"POST"); setIntent("welcome"); setNotice(""); setSession(null);
  });
  const activeRun = !!studio.runId && (!studio.run || !["completed","failed","cancelled"].includes(studio.run.status));
  const decide = (approved: boolean, revise: boolean) => act(async () => {
    const status = await studio.command("plan-approval",{approved,revise,feedback: feedback.trim() || null, edited_plan:null, expected_plan_hash:studio.run?.plan_hash});
    showToast("Plan decision " + status); setFeedback("");
  });
  const loginRequired = !session && (view === "projects" || view === "new-project");
  const authForm = <section className="page new-project-page"><div className="new-project-inner">
    <h1>{register ? "Create an account" : "Sign in"}</h1>
    <form className="new-project-form" onSubmit={e => {
      e.preventDefault();
      const form = e.currentTarget;
      const fields = new FormData(form);
      const credentials = { email: String(fields.get("email")).trim(), password: String(fields.get("password")) };
      void act(async () => {
        if (register) {
          await studio.api("/auth/register",dto.user,"POST",credentials);
          form.reset(); setRegister(false); setNotice("Account created. Sign in to continue."); return;
        }
        const next = await studio.api("/auth/login",dto.session,"POST",credentials);
        form.reset(); setIntent(view); setNotice(""); setSession(next);
      });
    }}>
      <label className="project-name-field">Email<input name="email" type="email" autoComplete="email" required maxLength={255}/></label>
      <label className="project-name-field">Password<input name="password" type="password" autoComplete={register ? "new-password" : "current-password"} minLength={register ? 8 : 1} maxLength={128} required/></label>
      <button className="primary-button">{register ? "Register" : "Sign in"}</button>
      <button type="button" className="secondary-button" onClick={() => setRegister(!register)}>{register ? "Use an existing account" : "Create an account"}</button>
    </form></div></section>;
  const workspaceControls = <div className="new-project-form workspace-select">
    {!!studio.workspaces.data?.length && <label className="project-name-field">Workspace<select value={wsId} onChange={e => setWorkspaceId(e.target.value)}>
      {studio.workspaces.data.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>}
    <form className="create-project-controls" onSubmit={e => { e.preventDefault(); void act(async () => {
      const ws = await studio.api("/workspaces",dto.workspace,"POST",{name:workspaceName.trim()});
      await studio.workspaces.refetch(); setWorkspaceId(ws.id); setWorkspaceName("");
    }); }}>
      <label className="project-name-field">New workspace<input required maxLength={150} value={workspaceName} onChange={e => setWorkspaceName(e.target.value)} /></label>
      <button className="toolbar-button" disabled={!workspaceName.trim()}>Create workspace</button>
    </form></div>;
  const hasProjectWorkspace = view === "workspace" || view === "preview";

  const changeFontScale = (direction: "up" | "down" | "reset") => {
    const index = FONT_SCALE_LEVELS.indexOf(fontScale);
    const next = direction === "reset" ? 100 : FONT_SCALE_LEVELS[
      Math.max(0, Math.min(index + (direction === "up" ? 1 : -1), FONT_SCALE_LEVELS.length - 1))
    ];
    document.documentElement.dataset.fontScale = String(next);
    document.documentElement.style.setProperty("--app-font-scale", String(next / 100));
    try { localStorage.setItem(FONT_SCALE_KEY, String(next)); } catch { /* Scaling still works without storage. */ }
  };
  const setAccessibilityPreference = (attribute: "highContrast" | "wideSpacing", key: string, enabled: boolean) => {
    document.documentElement.dataset[attribute] = String(enabled);
    try { localStorage.setItem(key, String(enabled)); } catch { /* Preference remains usable without storage. */ }
  };
  const resetAccessibility = () => {
    changeFontScale("reset");
    setAccessibilityPreference("highContrast", HIGH_CONTRAST_KEY, false);
    setAccessibilityPreference("wideSpacing", WIDE_SPACING_KEY, false);
  };

  const downloadProject = async () => {
    if (isDownloading) return;
    setIsDownloading(true);
    try {
      const slug = slugifyProjectName(projectName);
      const exportFiles = Object.entries(files).map(([path, content]) => ({ path: slug + "/" + path, content }));
      const blob = createZipBlob(exportFiles);
      downloadBlob(blob, `${slug}.zip`);
      showToast("Project ZIP downloaded.");
    } catch {
      showToast("Couldn't create the ZIP download. Please try again.");
    } finally {
      setIsDownloading(false);
    }
  };

  const renderSidebar = () => (
    <>
      <button
        type="button"
        className={`sidebar-mobile-overlay ${mobileSidebarOpen ? "open" : ""}`}
        aria-label="Close navigation menu"
        aria-hidden={!mobileSidebarOpen}
        tabIndex={mobileSidebarOpen ? 0 : -1}
        onClick={closeSidebar}
      />
      <aside ref={sidebarRef} id="workspace-sidebar" className={`sidebar ${mobileSidebarOpen ? "mobile-open" : ""}`} aria-label="Workspace sidebar" role={mobileSidebarOpen ? "dialog" : undefined} aria-modal={mobileSidebarOpen || undefined}>
        <div className="sidebar-header">
          <span>Workspace</span>
          <div className="sidebar-header-actions">
            <button
              className="sidebar-collapse-toggle"
              type="button"
              onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!sidebarCollapsed}
              aria-controls="workspace-sidebar"
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {sidebarCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
            </button>
            <button
              className="sidebar-mobile-close"
              type="button"
              onClick={closeSidebar}
              aria-label="Close menu"
              title="Close menu"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        <nav className="sidebar-nav" aria-label="Workspace navigation">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className={`nav-item${id === "new-project" ? " nav-item-create" : ""}${sitePage === "home" && view === id ? " active" : ""}`}
              aria-label={label}
              aria-current={sitePage === "home" && view === id ? "page" : undefined}
              title={label}
              onClick={() => {
                setSitePage("home");
                if (id === "new-project") {
                  setPrompt("");
                  setProjectTitle("");
                }
                setView(id);
                setMobileSidebarOpen(false);
              }}
            >
              <Icon size={16} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button
            className={`nav-item ${sitePage === "home" && view === "settings" ? "active" : ""}`}
            type="button"
            aria-label="Settings"
            aria-current={sitePage === "home" && view === "settings" ? "page" : undefined}
            title="Settings"
            onClick={() => { setSitePage("home"); setView("settings"); setMobileSidebarOpen(false); }}
          >
            <Settings size={16} aria-hidden="true" />
            <span>Settings</span>
          </button>
          <div className="team-switcher" aria-label="Workspace">
            <span className="team-avatar" aria-hidden="true">W</span>
            <span className="team-name">{studio.workspaces.data?.find(w => w.id === (hasProjectWorkspace ? studio.project?.workspace_id : wsId))?.name ?? "Workspace"}</span>
          </div>
        </div>
      </aside>
    </>
  );

  const renderWorkspaceTopbar = () => (
    <header className="workspace-topbar">
      <div className="breadcrumbs">
        <button
          type="button"
          ref={sidebarButton}
          className="mobile-sidebar-trigger"
          onClick={() => setMobileSidebarOpen(true)}
          aria-label="Open menu"
          aria-expanded={mobileSidebarOpen}
          aria-controls="workspace-sidebar"
          title="Open menu"
        >
          <PanelLeft size={16} />
        </button>
        <button type="button" onClick={() => setView("projects")}>Projects</button>
        <ChevronRight size={14} aria-hidden="true" />
        <button type="button" onClick={() => setView("workspace")}>{projectName}</button>
        {view === "workspace" && (
          <>
            <ChevronRight size={14} aria-hidden="true" />
            <span>Files</span>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>{activeFile.split("/").pop()}</strong>
          </>
        )}
        {view === "preview" && (
          <>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>Preview</strong>
          </>
        )}
      </div>
      <div className="topbar-actions">
        <span className={`status-pill ${view === "preview" ? "status-pill-live" : ""}`}>
          <span className={`status-dot ${view === "preview" ? "live" : ""}`} aria-hidden="true" />
          {view === "preview" ? studio.preview?.status ?? "Preview" : "Workspace"}
        </span>

        <button
          type="button"
          className={`toolbar-button ${showFilesPanel ? "is-active" : ""}`}
          onClick={() => setShowFilesPanel((value) => !value)}
          aria-pressed={showFilesPanel}
          aria-expanded={showFilesPanel}
          aria-controls="project-files"
          aria-label={showFilesPanel ? "Hide files panel" : "Show files panel"}
          title={showFilesPanel ? "Hide files panel" : "Show files panel"}
        >
          <FolderTree size={14} />
          <span className="toolbar-label">Files</span>
        </button>

        <button
          type="button"
          className={`toolbar-button ${view === "preview" ? "is-active" : ""}`}
          onClick={() => setView(view === "preview" ? "workspace" : "preview")}
          aria-pressed={view === "preview"}
          aria-label={view === "preview" ? "Back to code workspace" : "Open preview"}
          title={view === "preview" ? "Back to code workspace" : "Open preview"}
        >
          {view === "preview" ? <Code2 size={14} /> : <Eye size={14} />}
          <span className="toolbar-label">{view === "preview" ? "Code" : "Preview"}</span>
        </button>

        <button
          type="button"
          className="toolbar-button"
          onClick={downloadProject}
          disabled={isDownloading || !Object.keys(files).length}
          aria-label="Download project ZIP"
          title="Download project ZIP"
        >
          <Download size={14} />
          <span className="toolbar-label">{isDownloading ? "Downloading..." : "Download"}</span>
        </button>

        <button type="button" className="primary-button compact publish-action" disabled title="Publishing is not connected in this preview.">
          <Rocket size={14} /> <span className="toolbar-label">Publish</span>
        </button>
      </div>
    </header>
  );

  const renderProjects = () => (
    <div className="page dashboard-page">
      <div className="page-heading-row">
        <div>
          <p className="page-kicker">Workspace</p>
          <h1>Projects</h1>
          <p className="page-lead">Pick up where you left off, or start something new.</p>
        </div>
        <div className="project-tools">
          <label className="search-field">
            <Search size={16} aria-hidden="true" />
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search projects" aria-label="Search projects" />
          </label>
          <button
            type="button"
            className="primary-button"
            onClick={() => {
              setPrompt("");
              setProjectTitle("");
              setView("new-project");
            }}
          >
            <Plus size={16} /> New project
          </button>
        </div>
      </div>

      {workspaceControls}
      {initialProject && <button className="toolbar-button" onClick={() => openProject(initialProject)}>Open linked project</button>}
      <div className="section-row">
        <h2 className="section-title">Recent projects</h2>
        <label><input type="checkbox" checked={showArchived} onChange={e => setShowArchived(e.target.checked)} /> Show archived</label>
        <span className="section-meta">{filteredProjects.length} projects</span>
      </div>
      <div className="project-grid">
        {filteredProjects.map((project) => {
          const Icon = Layers;
          return (
            <article className="project-card" key={project.id}>
            <button type="button" className="project-card-main" onClick={() => openProject(project.id)} aria-label={`${project.status === "archived" ? "Reopen" : "Open"} ${project.name}`}>
              <span className="project-card-top">
                <span className="project-icon"><Icon size={16} aria-hidden="true" /></span>
                <span className="project-card-open" aria-hidden="true">
                  {project.status === "archived" ? "Reopen" : "Open"} <ChevronRight size={14} />
                </span>
              </span>
              <strong className="project-card-title">{project.name}</strong>
              <span className="project-card-description">{project.description}</span>
              <span className="project-card-meta">
                <span><GitBranch size={13} aria-hidden="true" /> {project.status}</span>
                <span>Updated {new Date(project.updated_at).toLocaleDateString()}</span>
              </span>
            </button>
            <button type="button" className="toolbar-button project-archive" disabled={busy || project.status === "archived"}
              aria-label={`Delete project ${project.name}`}
              title={project.status === "archived" ? "Already archived. Permanent deletion is unavailable; source and application databases are kept." : "Archive this project; permanent deletion is unavailable."}
              onClick={() => deleteProject(project)}>Delete project</button>
            </article>
          );
        })}
        {filteredProjects.length === 0 && <div className="empty-search">No projects match “{search}”.</div>}
      </div>
    </div>
  );

  const renderWelcome = () => (
    <div className="page welcome-page">
      <div className="welcome-index">
        <span><span className="index-square" aria-hidden="true" /> Studio / Home</span>
        <span>Website workspace</span>
      </div>
      <div className="welcome-content">
        <p className="welcome-eyebrow">The website workbench</p>
        <h1>From a brief<br className="welcome-break" /> to a website<span aria-hidden="true">.</span></h1>
        <p className="welcome-description">
          Describe the site you want to make, review generated code, and check the result in a browser preview.
        </p>
        <div className="welcome-actions">
          <button
            type="button"
            className="primary-button"
            onClick={() => {
              setPrompt("");
              setProjectTitle("");
              setView("new-project");
            }}
          >
            Start a project <ArrowRight size={16} aria-hidden="true" />
          </button>
          <button type="button" className="secondary-button" onClick={() => setView("projects")}>
            Open projects
          </button>
        </div>
      </div>
      <figure className="welcome-aside">
        <figcaption className="aside-window-bar">
          <span><Code2 size={16} aria-hidden="true" /> Sample project</span>
          <span>Home page</span>
        </figcaption>
        <div className="aside-window-body">
          <div className="aside-note">
            <span className="aside-note-label">Project brief</span>
            <p>“A neighborhood print studio with classes, open sessions, and a way to get in touch.”</p>
          </div>
          <div className="aside-preview-card">
            <div className="aside-preview-top"><strong>Folio Print Studio</strong><span>Workshops / Open studio</span></div>
            <div className="folio-composition">
              <div>
                <p className="aside-headline">Make an<br /> impression</p>
                <p className="folio-caption">Printmaking for curious hands</p>
              </div>
              <svg className="folio-print" viewBox="0 0 192 192" role="img" aria-label="Geometric print in violet and yellow">
                <rect width="192" height="192" fill="var(--ink)" />
                <path d="M0 0h96v96A96 96 0 0 1 0 0ZM96 192V96a96 96 0 0 1 96 96Z" fill="var(--violet)" />
                <path d="M96 0h96a96 96 0 0 1-96 96ZM0 192a96 96 0 0 1 96-96v96Z" fill="var(--yellow)" />
                <circle cx="96" cy="96" r="28" fill="var(--cream)" />
              </svg>
            </div>
            <div className="folio-footer"><span>Learn the craft</span><span>Find a session <ArrowRight size={14} aria-hidden="true" /></span></div>
          </div>
        </div>
      </figure>
      <ol className="welcome-proof" aria-label="Project workflow">
        <li className="proof-item"><span className="proof-mark" aria-hidden="true">01</span><div><h2>Brief</h2><p>Describe the pages you need and who they’re for.</p></div></li>
        <li className="proof-item"><span className="proof-mark" aria-hidden="true">02</span><div><h2>Code</h2><p>Open the editor to inspect the generated source.</p></div></li>
        <li className="proof-item"><span className="proof-mark" aria-hidden="true">03</span><div><h2>Preview</h2><p>See how a site looks at desktop and mobile widths.</p></div></li>
      </ol>
      <div className="studio-marquee" aria-hidden="true">
        <div className="studio-marquee-track">
          {Array.from({ length: 5 }, (_, index) => (
            <span key={index}>Project brief <Check size={16} /> Source code <Code2 size={16} /> Browser preview <Monitor size={16} /></span>
          ))}
        </div>
      </div>
    </div>
  );

  const renderNewProject = () => (
    <div className="page new-project-page">
      <div className="new-project-inner">
        <p className="page-kicker">New project</p>
         <h1>Write a project brief</h1>
         <p className="page-lead">Name your site and describe the pages or features it needs.</p>
        {workspaceControls}
        <label className="project-name-field">Generation mode<select value={demoMode ? "demo" : "live"} onChange={e => {setDemoMode(e.target.value === "demo"); if (e.target.value === "demo") setProjectTitle("QuickNotes — Demo fixture");}}>
          <option value="live">Live AI generation</option><option value="demo">Demo Mode — QuickNotes fixture (no inference)</option>
        </select></label>
        {demoMode && <p role="status">Demo Mode uses fixed, inspectable QuickNotes files. Plan and revision approval are still required. Build and Daytona preview run for real. PostgreSQL-ready source; preview uses isolated SQLite.</p>}
        <form
          className="new-project-form"
          onSubmit={(event) => {
            event.preventDefault();
            createProject();
          }}
        >
          <label className="project-name-field">
            <span>Project name</span>
            <input
              value={projectTitle} readOnly={demoMode}
              onChange={(event) => setProjectTitle(event.target.value)}
              placeholder="Neighborhood art studio"
              maxLength={60}
              required
            />
          </label>
          <label className="project-name-field">
            <span>Description</span>
            <textarea
              className="project-description"
              value={demoMode ? "QuickNotes deterministic fixture: add, edit and delete notes. No AI inference." : prompt} readOnly={demoMode}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="A simple site for a neighborhood art studio. It should show upcoming classes, recent work, and a way to get in touch."
              aria-label="Project description"
              required
              minLength={10} maxLength={1000}
            />
          </label>
          <div className="create-project-controls">
            <p className="form-note">{demoMode ? "Create a labelled fixture project through the normal approval pipeline." : "Create the project and submit its brief for planning."}</p>
            <button className="primary-button" type="submit" disabled={!wsId}>
              Create project <ArrowRight size={16} />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
  const renderFileButton = (path: string) => (
    <button type="button" key={path} className={`tree-row file-row ${activeFile === path ? "selected" : ""}`}
      aria-current={activeFile === path ? "true" : undefined} onClick={() => setActiveFile(path)}>
      <FileCode2 size={14} aria-hidden="true" /> {path}
    </button>
  );

  const renderFileTree = () => (
    <aside className="file-explorer" id="project-files" aria-label="Project files" hidden={!showFilesPanel}>
      <div className="subpanel-heading">
        <span>Files</span>
      </div>
      <div className="tree-root">
        <ChevronDown size={14} aria-hidden="true" />
        <Folder size={14} aria-hidden="true" />
        {projectName.toLowerCase().replace(/[^a-z0-9]+/g, "-")}
      </div>
      <div className="tree-branch">
        {Object.keys(files).map(renderFileButton)}
      </div>
      <div className="explorer-footer">{studio.reviewing ? "Candidate files" : "Saved revision"}</div>
    </aside>
  );

  const renderEditor = () => (
    <section className="code-workbench">
      <div className="editor-tabs">
        <div className="editor-tab"><FileCode2 size={14} aria-hidden="true" /> {activeFile.split("/").pop()}</div>
        <div className="editor-tab-spacer" />
      </div>
      <div className="monaco-wrap">
        {activeFile ? <Editor
          height="100%"
          path={`${studio.project?.id}/${activeFile}`}
          theme={dark ? "vs-dark" : "light"}
          value={code}

          options={{
            readOnly: true,
            minimap: { enabled: false },
            fontSize: 13 * fontScale / 100,
            lineHeight: 22 * fontScale / 100,
            wordWrap: "on",
            fontFamily: getMonoFontFamily(),
            automaticLayout: true,
            lineNumbersMinChars: 3,
            scrollBeyondLastLine: false,
            padding: { top: 16 },
            renderLineHighlight: "line",
            overviewRulerBorder: false,
          }}
        /> : <p className="editor-loading">No source files available yet.</p>}
      </div>
      <div className="terminal-panel">
        <div className="terminal-tabs">
          {["Terminal", "Output", "Problems"].map((tab) => (
            <button type="button" className={terminalTab === tab ? "selected" : ""} key={tab} onClick={() => setTerminalTab(tab)}>
              {tab}
            </button>
          ))}
          <div className="terminal-tabs-spacer" />
        </div>
        <div className="terminal-output">
          {terminalTab === "Terminal" && <div className="terminal-muted">Terminal commands are not connected in this preview.</div>}
          {terminalTab === "Output" && <div className="terminal-muted">{studio.events.at(-1) ?? "Waiting for agent output."}</div>}
          {terminalTab === "Problems" && <div className="terminal-muted">{actionError || "No diagnostics available."}</div>}
        </div>
      </div>
      <div className="code-statusbar"><span>{activeFile}</span><span>UTF-8</span></div>
    </section>
  );

  const renderChat = () => (
    <aside className="chat-panel">
      <div className="subpanel-heading chat-heading">
        <span><Bot size={14} aria-hidden="true" /> Assistant</span>
        <span className="panel-note">{studio.run?.status.replaceAll("_"," ") ?? "Workspace"}</span>
      </div>
      <div className="chat-history">
        {fixtureProject && <p role="status">Demo Mode — deterministic QuickNotes fixture. No AI inference. Build and Daytona results are real. Preview uses isolated SQLite.</p>}
        <p>{studio.project?.description}</p>
        {studio.run && <section className="agent-execution"><h3>{studio.run.phase?.replaceAll("_"," ") ?? studio.run.status}</h3>
          {!studio.run.agent_available && <p>Agent progress is temporarily unavailable.</p>}
          {studio.events.map((message,i) => <p key={i}>{message}</p>)}
          {studio.run.cancellation && <p>Cancellation {studio.run.cancellation.delivery} ? Cleanup {studio.run.cancellation.cleanup_status}</p>}
        </section>}
        {(studio.dispatchFailed || (activeRun && studio.run && !studio.run.agent_available)) &&
          <button className="toolbar-button" onClick={() => act(studio.resume)}>Retry dispatch</button>}
        {studio.run?.phase === "awaiting_plan" && studio.run.plan && studio.run.plan_hash && studio.run.status === "running" &&
          <section className="agent-execution"><h3>{studio.run.plan.title}</h3><p>{studio.run.plan.summary}</p>
            <details><summary>Architecture plan</summary><pre>{JSON.stringify(studio.run.plan,null,2)}</pre></details>
            <label className="project-name-field">Plan feedback<textarea value={feedback} maxLength={2000} onChange={e => setFeedback(e.target.value)}/></label>
            <button className="toolbar-button" onClick={() => decide(true,false)}>Approve plan</button>
            <button className="toolbar-button" disabled={fixtureProject || !feedback.trim()} title={fixtureProject ? "Demo fixture content is fixed. Create a live project for custom requirements." : undefined} onClick={() => decide(false,true)}>Request revision</button>
            <button className="toolbar-button" onClick={() => decide(false,false)}>Reject plan</button></section>}
        {studio.reviewing && studio.candidate && <section className="agent-execution"><h3>Review candidate</h3>
          <p>{studio.candidate.files.length} files ? {studio.candidate.source_hash.slice(0,12)}</p>
          <button className="primary-button" onClick={() => act(studio.approve)}>Approve this revision</button></section>}
        {activeRun && <button className="toolbar-button" onClick={() => act(async () => {showToast("Cancellation " + await studio.command("cancel"));})}>Cancel run</button>}
      </div>
      <div className="chat-composer">
        <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe a change" aria-label="Message WebX Studio" />
        <div className="composer-actions">
          <span className="composer-hint">{activeRun ? "Run in progress" : "Describe the next change"}</span>
          <button type="button" className="composer-send" aria-label="Send message" disabled={activeRun || prompt.trim().length < 10} onClick={sendPrompt}><Send size={14} /></button>
        </div>
      </div>
    </aside>
  );

  const renderWorkspace = () => (
    <div className={`workbench-layout ${showFilesPanel ? "files-open" : "files-closed"}`}>
      {renderFileTree()}
      {renderEditor()}
      {renderChat()}
    </div>
  );

  const renderPreview = () => (
    <div className={`preview-layout ${showFilesPanel ? "files-open" : "files-closed"} ${previewMaximized ? "preview-maximized" : ""}`}>
      {renderFileTree()}
      {!previewMaximized && (
        <aside className="preview-assistant">
          <div className="subpanel-heading"><span><Bot size={14} aria-hidden="true" /> Notes</span></div>
          <div className="preview-chat-message"><p>{studio.previewAllowed ? "Preview this exact revision." : "Preview becomes available when a candidate is ready."}</p></div>
          {studio.previewAllowed && <div className="task-checklist">
            <button className="toolbar-button" onClick={() => act(async () => {showToast("Preview start " + await studio.command("preview/start",{candidate_id:studio.run!.candidate_id,source_hash:studio.run!.source_hash}));})}>Start preview</button>
            <button className="toolbar-button" onClick={() => act(async () => {showToast("Preview stop " + await studio.command("preview/stop"));})}>Stop preview</button></div>}
        </aside>
      )}
      <section className="live-preview">
        <div className="preview-tabs">
          <button type="button" className="selected"><Eye size={14} /> <span className="toolbar-label">Preview</span></button>
          <button type="button" onClick={() => setView("workspace")}><Code2 size={14} /> <span className="toolbar-label">Code</span></button>
          <div className="preview-tab-spacer" />
          <div className="preview-device-group" role="group" aria-label="Preview device width">
            <button type="button" className={`device-button ${previewDevice === "desktop" ? "selected" : ""}`} onClick={() => setPreviewDevice("desktop")} aria-pressed={previewDevice === "desktop"} aria-label="Desktop preview">
              <Monitor size={14} /> <span className="toolbar-label">Desktop</span>
            </button>
            <button type="button" className={`device-button ${previewDevice === "mobile" ? "selected" : ""}`} onClick={() => setPreviewDevice("mobile")} aria-pressed={previewDevice === "mobile"} aria-label="Mobile preview">
              <Smartphone size={14} /> <span className="toolbar-label">Mobile</span>
            </button>
          </div>
          <button
            type="button"
            className="device-button"
            onClick={() => setPreviewMaximized((value) => !value)}
            aria-pressed={previewMaximized}
            aria-label={previewMaximized ? "Exit maximized preview" : "Maximize preview"}
            title={previewMaximized ? "Exit maximized preview" : "Maximize preview"}
          >
            {previewMaximized ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            <span className="toolbar-label">{previewMaximized ? "Minimize" : "Maximize"}</span>
          </button>
        </div>
        <div className="browser-toolbar">
          <div className="address-bar"><span>{studio.url ? (fixtureProject ? "Daytona live preview · Demo fixture" : "Daytona live preview") : "No live preview"}</span>{studio.url && <a href={studio.url} target="_blank" rel="noopener noreferrer" aria-label="Open live preview"><ExternalLink size={13}/></a>}</div>
          <span className="preview-size-note">{previewDevice === "mobile" ? "Mobile viewport" : "Desktop viewport"}</span>
        </div>
        <div className="preview-viewport" data-device={previewDevice}>
          <div className={`preview-frame ${previewDevice}`}>
            {studio.url ? <iframe title="Generated project preview" src={studio.url} sandbox="allow-scripts allow-forms allow-same-origin" referrerPolicy="no-referrer" /> : <p className="editor-loading">No live preview available.</p>}
          </div>
        </div>
      </section>
    </div>
  );

  const accessibilityActions = (
    <div className="accessibility-control" ref={accessibilityRef}>
      <button ref={accessibilityButton} type="button" className={`site-header-accessibility ${showAccessibility ? "is-active" : ""}`}
        onClick={() => setShowAccessibility((value) => !value)} aria-haspopup="dialog" aria-expanded={showAccessibility}
        aria-controls="accessibility-panel" aria-label="Accessibility settings" title="Accessibility settings">
        <Accessibility size={21} strokeWidth={2.25} aria-hidden="true" />
        <span className="toolbar-label">Accessibility</span>
      </button>
      {showAccessibility && (
        <div className="accessibility-panel" id="accessibility-panel" role="dialog" aria-label="Accessibility settings">
          <div className="accessibility-panel-header"><strong>Font size</strong><span role="status" aria-live="polite">{fontScale}%</span></div>
          <p className="accessibility-panel-copy">Adjust WebX Studio text for comfortable reading.</p>
          <div className="accessibility-controls">
            <button type="button" className="toolbar-button" onClick={() => changeFontScale("down")} aria-label="Decrease font size" disabled={fontScale === FONT_SCALE_LEVELS[0]}><Minus size={14} /> <span>A-</span></button>
            <button type="button" className="toolbar-button" onClick={() => changeFontScale("reset")} aria-label="Reset font size to default"><RotateCcw size={14} /> <span>Reset</span></button>
            <button type="button" className="toolbar-button" onClick={() => changeFontScale("up")} aria-label="Increase font size" disabled={fontScale === FONT_SCALE_LEVELS[FONT_SCALE_LEVELS.length - 1]}><Plus size={14} /> <span>A+</span></button>
          </div>
          <div className="accessibility-scale" aria-hidden="true">{FONT_SCALE_LEVELS.map((level) => <span key={level} className={level === fontScale ? "active" : ""}>{level}%</span>)}</div>
          <div className="accessibility-options">
            <button type="button" className={`toolbar-button preference-toggle ${highContrast ? "is-active" : ""}`} aria-pressed={highContrast} onClick={() => setAccessibilityPreference("highContrast", HIGH_CONTRAST_KEY, !highContrast)}><Contrast size={14} aria-hidden="true" /> High contrast</button>
            <button type="button" className={`toolbar-button preference-toggle ${wideSpacing ? "is-active" : ""}`} aria-pressed={wideSpacing} onClick={() => setAccessibilityPreference("wideSpacing", WIDE_SPACING_KEY, !wideSpacing)}><StretchHorizontal size={14} aria-hidden="true" /> Wide spacing</button>
          </div>
          <button type="button" className="toolbar-button" onClick={resetAccessibility}><RotateCcw size={14} aria-hidden="true" /> Reset to default</button>
        </div>
      )}
    </div>
  );

  return (
    <>
    <div inert={mobileSidebarOpen || busy}>
    <SiteHeader
      items={siteLinks}
      page={sitePage === "home" && view !== "welcome" ? null : sitePage}
      dark={dark}
      onThemeChange={toggleTheme}
       onNavigate={(page) => { setSitePage(page); setView("welcome"); }}
       onAuth={mode => {setRegister(mode === "signin"); setSitePage("home"); setView("projects");}}
       authenticatedActions={session ? <button className="site-login" type="button" onClick={logout}>Log out</button> : undefined}
       accessibilityActions={accessibilityActions}
     />
    </div>
    <div inert={busy} aria-busy={busy} className={`studio-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""} ${hasProjectWorkspace ? "workspace-active" : ""}`}>
      {renderSidebar()}
      <main id="main-content" className="main-content" tabIndex={-1} inert={mobileSidebarOpen}>
        {!hasProjectWorkspace && <div className="mobile-workspace-nav">
          <button ref={sidebarButton} type="button" className="mobile-sidebar-trigger" aria-label="Open menu"
            aria-controls="workspace-sidebar" aria-expanded={mobileSidebarOpen} onClick={() => setMobileSidebarOpen(true)}>
            <PanelLeft size={16} aria-hidden="true" />
          </button>
          <span>Workspace navigation</span>
        </div>}
        {notice && <p role="status">{notice}</p>}
        {(actionError || studio.error) && <div className="resource-panel" role="alert">{actionError || (studio.error instanceof Error ? studio.error.message : "Workspace unavailable.")}
          <button type="button" className="toolbar-button" onClick={() => {setActionError(""); void studio.refresh();}}>Refresh</button></div>}
        {sitePage === "home" && loginRequired ? authForm : sitePage === "home" ? <>
        {view === "settings" && <section className="site-resource">
          <h1>Settings</h1>
          <article className="resource-panel resource-panel-wide">
            <h2>Appearance</h2>
            <p>Choose the theme for your workspace. Your preference is saved on this device.</p>
            <button className="toolbar-button" type="button" onClick={toggleTheme}>
              Switch to {dark ? "light" : "dark"} mode
            </button>
          </article>
          <article className="resource-panel">
            <h2>Accessibility</h2>
            <p>Use the Accessibility control in the workspace toolbar to adjust text size, contrast, and spacing. Preferences are saved on this device.</p>
            <button type="button" className="toolbar-button" onClick={() => setShowAccessibility(true)}
              aria-label="Open accessibility settings">
              <Accessibility size={16} aria-hidden="true" /> Accessibility settings
            </button>
          </article>
          <article className="resource-panel resource-panel-wide">
            <h2>Account</h2>
            <p>{session?.user.email ?? "Sign in to manage projects."}</p>
            <button className="toolbar-button" onClick={session ? logout : () => setView("projects")}><LogOut size={14}/> {session ? "Log out" : "Sign in"}</button>
          </article>
        </section>}
        {view === "welcome" && renderWelcome()}
        {view === "projects" && renderProjects()}
        {view === "new-project" && renderNewProject()}
        {view === "workspace" && <>{renderWorkspaceTopbar()}{renderWorkspace()}</>}
        {view === "preview" && <>{renderWorkspaceTopbar()}{renderPreview()}</>}
        </> : <section className="site-resource">
          <h1>{siteLinks.find(({ id }) => id === sitePage)?.label}</h1>
          {sitePage === "templates" && <>
            <div className="resource-panel resource-panel-wide">
              <p>Start with a project description and make it your own. A template library isn&apos;t connected in this preview.</p>
              <a href="#home" className="primary-button">Go to homepage</a>
            </div>
          </>}
          {sitePage === "documentation" && <>
            <p className="resource-intro">Use this workspace to plan a website, explore the editor, and preview a project.</p>
            <article className="resource-panel">
              <h2>Create a project</h2>
              <p>Choose New project in the sidebar, give your project a name, and describe the website you want to build.</p>
            </article>
            <article className="resource-panel resource-panel-wide">
              <h2>Edit and preview</h2>
              <p>Open a project to inspect its files and request changes. Use Files to show the project files when you need them, and Preview to check desktop and mobile layouts.</p>
            </article>
            <article className="resource-panel">
              <h2>Preview limitations</h2>
              <p>Start a preview when a candidate is ready. Approve its exact files to save a revision.</p>
            </article>
          </>}
          {sitePage === "support" && <>
            <p className="resource-intro">Need help getting started? Visit <a href="#documentation">Documentation</a> for a walkthrough of the workspace.</p>
            <article className="resource-panel resource-panel-wide">
              <h2>Before you reload</h2>
              <p>After reloading, sign in again to reopen your saved projects.</p>
            </article>
            <article className="resource-panel">
              <h2>Contact support</h2>
              <p>A support channel hasn&apos;t been configured for this preview.</p>
            </article>
          </>}
        </section>}
      </main>
      {toast && <div className="toast-message" role="status" aria-live="polite"><Check size={15} aria-hidden="true" /> {toast}</div>}
    </div>
    </>
  );
}
