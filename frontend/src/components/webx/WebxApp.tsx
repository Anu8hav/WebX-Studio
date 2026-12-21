"use client";

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import dynamic from "next/dynamic";
import {
  Accessibility,
  Contrast,
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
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
  LayoutGrid,
  LogOut,
  Layers,
  type LucideIcon,
  Maximize2,
  Minimize2,
  Minus,
  Monitor,
  PanelLeft,
  Play,
  Plus,
  RotateCcw,
  Rocket,
  Search,
  Send,
  Settings,
  ShoppingCart,
  Smartphone,
  StretchHorizontal,
  X,
  Zap,
} from "lucide-react";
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

interface Project {
  name: string;
  description: string;
  icon: LucideIcon;
  branch: string;
  updated: string;
}

const FONT_SCALE_LEVELS = [85, 90, 100, 110, 125, 150, 200] as const;
const FONT_SCALE_KEY = "site-studio-font-scale";
const HIGH_CONTRAST_KEY = "site-studio-high-contrast";
const WIDE_SPACING_KEY = "site-studio-wide-spacing";

const projects: Project[] = [
  {
    name: "Acme Marketing Site",
    description: "A marketing site for a small team, with pages that are easy to update.",
    icon: Layers,
    branch: "main",
    updated: "12 min ago",
  },
  {
    name: "ShopKit",
    description: "An online shop with checkout and a simple admin area.",
    icon: ShoppingCart,
    branch: "main",
    updated: "1 hr ago",
  },
  {
    name: "Analytics Dashboard",
    description: "Weekly product numbers and customer trends in one view.",
    icon: BarChart3,
    branch: "main",
    updated: "3 hr ago",
  },
  {
    name: "Docs Hub",
    description: "Product guides, searchable notes, and release history.",
    icon: BookOpen,
    branch: "main",
    updated: "6 hr ago",
  },
  {
    name: "SaaS Starter",
    description: "A starting point for a subscription app with teams and billing.",
    icon: Zap,
    branch: "main",
    updated: "1 day ago",
  },
  {
    name: "Portfolio v2",
    description: "A personal site for recent work, writing, and contact details.",
    icon: LayoutGrid,
    branch: "main",
    updated: "2 days ago",
  },
];

const navItems: { id: View; label: string; icon: LucideIcon }[] = [
  { id: "projects", label: "Projects", icon: LayoutDashboard },
  { id: "new-project", label: "New project", icon: Plus },
];

const starterCode = `import Image from "next/image"
import { Button } from "@/components/ui/button"
import { Hero } from "@/components/marketing/hero"
import { Features } from "@/components/marketing/features"
import { Pricing } from "@/components/marketing/pricing"

export default function Page() {
  return (
    <main className="min-h-screen">
      <Hero />
      <Features />
      <Pricing />
    </main>
  )
}`;

// Only files with available content belong to this local snapshot.
const starterFiles: Record<string, string> = {
  "app/(marketing)/page.tsx": starterCode,
  "app/(marketing)/layout.tsx": `import "../globals.css";\n\nexport default function Layout({ children }: { children: React.ReactNode }) {\n  return <html lang="en"><body>{children}</body></html>;\n}\n`,
  "app/globals.css": "body { margin: 0; font-family: system-ui, sans-serif; }\n",
  "package.json": JSON.stringify({
    name: "site-studio-snapshot", private: true, version: "0.1.0",
    scripts: { dev: "next dev", build: "next build", start: "next start" },
    dependencies: { next: "16.5.3", react: "19.3.1", "react-dom": "19.3.1" },
  }, null, 2) + "\n",
  "tsconfig.json": JSON.stringify({ compilerOptions: { jsx: "preserve", strict: true, module: "esnext", moduleResolution: "bundler" }, include: ["**/*.ts", "**/*.tsx"] }, null, 2) + "\n",
  "next.config.ts": "export default {};\n",
  "README.md": "# Local workspace snapshot\n\nOnly the files shown in the explorer are available. The sample page references components that are not provided. This is not a complete runnable app. Preview is static and does not execute these files. AI, runtime, publishing and backend storage are not connected.\n",
  ".gitignore": "node_modules\n.next\n.env*\ndist\n.DS_Store\n",
};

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

export default function WebxApp() {
  const [view, updateView] = useState<View>("welcome");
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
  const [projectName, setProjectName] = useState("Acme Marketing Site");
  const [projectTitle, setProjectTitle] = useState("");
  const [createdProjects, setCreatedProjects] = useState<Project[]>([]);
  const [activeProjectDescription, setActiveProjectDescription] = useState("");
  const [search, setSearch] = useState("");
  const [prompt, setPrompt] = useState("");
  const [projectFiles, setProjectFiles] = useState<Record<string, Record<string, string>>>({});
  const projectKey = `project:${projectName}`;
  const files = projectFiles[projectKey] ?? starterFiles;
  const [activeFile, setActiveFile] = useState("app/(marketing)/page.tsx");
  const code = files[activeFile] ?? "";
  const setCode = (content: string) => setProjectFiles((current) => ({
    ...current, [projectKey]: { ...(current[projectKey] ?? starterFiles), [activeFile]: content },
  }));
  const [terminalTab, setTerminalTab] = useState("Terminal");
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
    syncPage();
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

  const filteredProjects = useMemo(
    () =>
      [...createdProjects, ...projects].filter((project) =>
        `${project.name} ${project.description}`.toLowerCase().includes(search.toLowerCase())
      ),
    [createdProjects, search]
  );

  const showToast = (message: string) => setToast(message);

  const openProject = (name = "Acme Marketing Site", description?: string) => {
    setProjectName(name);
    setActiveProjectDescription(
      description ?? [...createdProjects, ...projects].find((project) => project.name === name)?.description ?? ""
    );
    setView("workspace");
  };

  const createProject = () => {
    const name = projectTitle.trim();
    const description = prompt.trim();

    if (!name || !description) {
      showToast("Add a project name and a short description to continue.");
      return;
    }

    if ([...createdProjects, ...projects].some((project) => project.name.toLowerCase() === name.toLowerCase())) {
      showToast("A project with that name already exists.");
      return;
    }

    const project: Project = { name, description, icon: Layers, branch: "main", updated: "just now" };
    setCreatedProjects((current) => [project, ...current]);
    setProjectName(name);
    setActiveProjectDescription(description);
    setPrompt("");
    setProjectTitle("");
    setView("workspace");
  };

  const sendPrompt = () => {
    if (!prompt.trim()) {
      showToast("Describe what you want to build first.");
      return;
    }
    showToast("AI chat isn't connected yet. Your message wasn't sent.");
  };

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
      const generatedAt = new Date().toISOString();
      const exportFiles = [
        {
          path: `${slug}/EXPORT-NOTES.md`,
          content: `# ${projectName}\n\n${activeProjectDescription || "Generated Site Studio project export."}\n\n## Included in this export\n- Project summary\n- Editable source snapshot from the Site Studio workspace\n\n## Notes\n- This export is generated from the current workspace state in this preview session.\n- AI generation, publishing, and backend project storage are not connected in this repository build.\n`,
        },
        {
          path: `${slug}/project.json`,
          content: JSON.stringify({
            name: projectName,
            description: activeProjectDescription,
            generatedAt,
            source: "site-studio-preview-export",
          }, null, 2) + "\n",
        },
        ...Object.entries(files).map(([path, content]) => ({ path: `${slug}/${path}`, content })),
      ];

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
            <span className="team-name">Personal workspace</span>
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
            <span>app</span>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>{activeFile.split("/").pop()}</strong>
          </>
        )}
        {view === "preview" && (
          <>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>Sample preview</strong>
          </>
        )}
      </div>
      <div className="topbar-actions">
        <span className={`status-pill ${view === "preview" ? "status-pill-live" : ""}`}>
          <span className={`status-dot ${view === "preview" ? "live" : ""}`} aria-hidden="true" />
          {view === "preview" ? "Static sample" : "Workspace"}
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
          disabled={isDownloading}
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

      <div className="section-row">
        <h2 className="section-title">Recent projects</h2>
        <span className="section-meta">{filteredProjects.length} projects</span>
      </div>
      <div className="project-grid">
        {filteredProjects.map((project) => {
          const Icon = project.icon;
          return (
            <button
              type="button"
              className="project-card"
              key={project.name}
              onClick={() => openProject(project.name, project.description)}
            >
              <span className="project-card-top">
                <span className="project-icon"><Icon size={16} aria-hidden="true" /></span>
                <span className="project-card-open" aria-hidden="true">
                  Open <ChevronRight size={14} />
                </span>
              </span>
              <strong className="project-card-title">{project.name}</strong>
              <span className="project-card-description">{project.description}</span>
              <span className="project-card-meta">
                <span><GitBranch size={13} aria-hidden="true" /> {project.branch}</span>
                <span>Updated {project.updated}</span>
              </span>
            </button>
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
          Describe the site you want to make, work directly in the code, and check the result in a browser preview.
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
        <li className="proof-item"><span className="proof-mark" aria-hidden="true">02</span><div><h2>Code</h2><p>Open the editor to inspect and revise the source.</p></div></li>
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
              value={projectTitle}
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
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="A simple site for a neighborhood art studio. It should show upcoming classes, recent work, and a way to get in touch."
              aria-label="Project description"
              required
              minLength={10}
            />
          </label>
          <div className="create-project-controls">
            <p className="form-note">This creates a local project in this preview. AI and publishing are not connected yet.</p>
            <button className="primary-button" type="submit">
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
      <FileCode2 size={14} aria-hidden="true" /> {path.split("/").pop()}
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
        <details open>
          <summary className="tree-row folder-row">app</summary>
          <div className="tree-branch nested">
            <details open>
              <summary className="tree-row folder-row">(marketing)</summary>
              {renderFileButton("app/(marketing)/layout.tsx")}
              {renderFileButton("app/(marketing)/page.tsx")}
            </details>
            {renderFileButton("app/globals.css")}
          </div>
        </details>
        {Object.keys(files).filter((path) => !path.includes("/")).map(renderFileButton)}
      </div>
      <div className="explorer-footer"><GitBranch size={13} aria-hidden="true" /> main <span className="footer-meta">Session only</span></div>
    </aside>
  );

  const renderEditor = () => (
    <section className="code-workbench">
      <div className="editor-tabs">
        <div className="editor-tab"><FileCode2 size={14} aria-hidden="true" /> {activeFile.split("/").pop()}</div>
        <div className="editor-tab-spacer" />
      </div>
      <div className="monaco-wrap">
        <Editor
          height="100%"
          path={`${encodeURIComponent(projectName)}/${activeFile}`}
          language={activeFile.endsWith(".css") ? "css" : activeFile.endsWith(".json") ? "json" : activeFile.endsWith(".md") ? "markdown" : "typescript"}
          theme={dark ? "vs-dark" : "light"}
          value={code}
          onChange={(value) => setCode(value || "")}
          options={{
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
        />
      </div>
      <div className="terminal-panel">
        <div className="terminal-tabs">
          {["Terminal", "Output", "Problems"].map((tab) => (
            <button type="button" className={terminalTab === tab ? "selected" : ""} key={tab} onClick={() => setTerminalTab(tab)}>
              {tab}{tab === "Problems" && <span className="problem-count">0</span>}
            </button>
          ))}
          <div className="terminal-tabs-spacer" />
        </div>
        <div className="terminal-output">
          {terminalTab === "Terminal" && <div className="terminal-muted">Terminal commands are not connected in this preview.</div>}
          {terminalTab === "Output" && <div className="terminal-muted">Build output will appear here when a runtime is connected.</div>}
          {terminalTab === "Problems" && <div className="terminal-muted">No problems detected in this preview.</div>}
        </div>
      </div>
      <div className="code-statusbar"><span>Ln 15, Col 13</span><span>TypeScript</span><span>UTF-8</span></div>
    </section>
  );

  const renderChat = () => (
    <aside className="chat-panel">
      <div className="subpanel-heading chat-heading">
        <span><Bot size={14} aria-hidden="true" /> Assistant</span>
        <span className="panel-note">Not connected</span>
      </div>
      <div className="chat-history">
        <div className="chat-message user-message">
          <p>{activeProjectDescription || "Describe what you'd like to work on."}</p>
        </div>
        <div className="chat-message assistant-message">
          <span className="message-avatar" aria-hidden="true"><Bot size={14} /></span>
          <p>AI is not connected in this preview. Your brief is saved for this session, and you can keep editing the code.</p>
        </div>
        <section className="agent-execution" aria-label="Build steps">
          <div className="agent-execution-heading">
            <span><Activity size={13} aria-hidden="true" /> A typical build</span>
          </div>
          <div className="agent-activity-list">
            <div className="agent-activity-row"><span className="agent-activity-state">1</span><div><strong>Plan</strong><small>Map the pages and content</small></div></div>
            <div className="agent-activity-row"><span className="agent-activity-state">2</span><div><strong>Design</strong><small>Set type, spacing, and color</small></div></div>
            <div className="agent-activity-row"><span className="agent-activity-state">3</span><div><strong>Build</strong><small>Write the page and components</small></div></div>
            <div className="agent-activity-row"><span className="agent-activity-state">4</span><div><strong>Review</strong><small>Check details and edge cases</small></div></div>
          </div>
        </section>
      </div>
      <div className="chat-composer">
        <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe a change" aria-label="Message WebX Studio" />
        <div className="composer-actions">
          <span className="composer-hint">AI not connected</span>
          <button type="button" className="composer-send" aria-label="Send message" onClick={sendPrompt}><Send size={14} /></button>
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
          <div className="preview-chat-message">
            <span className="message-avatar" aria-hidden="true"><Bot size={14} /></span>
            <p>This is a sample preview. It isn&apos;t connected to your code or an AI provider.</p>
          </div>
          <div className="preview-chat-message">
            <span className="message-avatar" aria-hidden="true"><Bot size={14} /></span>
            <p>Use Code to return to the editor. Your project brief stays in the workspace.</p>
          </div>
          <div className="task-checklist">
            <span><Check size={13} aria-hidden="true" /> Sample landing page</span>
            <span><Check size={13} aria-hidden="true" /> Desktop and mobile views</span>
            <span className="current-task"><Activity size={13} aria-hidden="true" /> Live runtime not connected</span>
          </div>
          <div className="chat-composer preview-composer">
            <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe a change" aria-label="Message WebX Studio" />
            <div className="composer-actions">
              <span className="composer-hint">AI not connected</span>
              <button type="button" className="composer-send" aria-label="Send message" onClick={sendPrompt}><Send size={14} /></button>
            </div>
          </div>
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
          <div className="address-bar"><span>Static sample · No runtime</span><ExternalLink size={13} aria-hidden="true" /></div>
          <span className="preview-size-note">{previewDevice === "mobile" ? "Mobile viewport" : "Desktop viewport"}</span>
        </div>
        <div className="preview-viewport" data-device={previewDevice}>
          <div className={`preview-frame ${previewDevice}`}>
            <div className={`mock-site ${previewDevice}`}>
              <div className="mock-site-nav">
                <div className="mock-site-logo"><span className="mock-logo-mark" aria-hidden="true">C</span> Commonplace</div>
                <div className="mock-site-links"><span>Product</span><span>Pricing</span><span>Notes</span></div>
                <div className="mock-site-auth"><span className="mock-link">Sign in</span><span className="mock-cta">Get started</span></div>
              </div>
              <div className="mock-hero">
                <div className="mock-hero-copy">
                  <p className="mock-kicker">For small product teams</p>
                  <h1>A calmer place to run the work.</h1>
                  <p className="mock-lead">Keep plans, decisions, and the people behind them in one place. Less catching up, more making.</p>
                  <div className="mock-hero-actions"><span className="mock-primary">Try it free <ArrowRight size={13} aria-hidden="true" /></span><span className="mock-secondary"><Play size={12} aria-hidden="true" /> See how it works</span></div>
                </div>
                <div className="mock-dashboard">
                  <div className="mock-dashboard-sidebar">
                    <span className="mock-side-item active">Projects</span>
                    <span className="mock-side-item">Team</span>
                    <span className="mock-side-item">Notes</span>
                    <span className="mock-side-item">Archive</span>
                  </div>
                  <div className="mock-dashboard-content">
                    <div className="mock-content-head">
                      <strong>Studio refresh</strong>
                      <span>Week 18</span>
                    </div>
                    <div className="mock-list">
                      <div className="mock-list-row"><span className="mock-check done" /><span>Write launch page</span><span className="mock-tag">Done</span></div>
                      <div className="mock-list-row"><span className="mock-check" /><span>Review pricing copy</span><span className="mock-tag muted">Today</span></div>
                      <div className="mock-list-row"><span className="mock-check" /><span>Collect feedback</span><span className="mock-tag muted">Thu</span></div>
                    </div>
                    <div className="mock-chart-card">
                      <div className="mock-chart-label">Work finished</div>
                      <div className="mock-chart"><i /><i /><i /><i /><i /><i /><i /></div>
                    </div>
                  </div>
                </div>
              </div>
              <div className="mock-features">
                <div><strong>Keep the thread</strong><span>Decisions stay next to the work they belong to.</span></div>
                <div><strong>Make room to focus</strong><span>Fewer check-ins, clearer next steps.</span></div>
                <div><strong>See what&apos;s moving</strong><span>A plain view of progress, without the noise.</span></div>
              </div>
            </div>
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
    <div inert={mobileSidebarOpen}>
    <SiteHeader
      items={siteLinks}
      page={sitePage === "home" && view !== "welcome" ? null : sitePage}
      dark={dark}
      onThemeChange={toggleTheme}
       onNavigate={(page) => { setSitePage(page); setView("welcome"); }}
       onAuth={() => showToast("Authentication isn't connected in this preview.")}
       accessibilityActions={accessibilityActions}
     />
    </div>
    <div className={`studio-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""} ${hasProjectWorkspace ? "workspace-active" : ""}`}>
      {renderSidebar()}
      <main id="main-content" className="main-content" tabIndex={-1} inert={mobileSidebarOpen}>
        {!hasProjectWorkspace && <div className="mobile-workspace-nav">
          <button ref={sidebarButton} type="button" className="mobile-sidebar-trigger" aria-label="Open menu"
            aria-controls="workspace-sidebar" aria-expanded={mobileSidebarOpen} onClick={() => setMobileSidebarOpen(true)}>
            <PanelLeft size={16} aria-hidden="true" />
          </button>
          <span>Workspace navigation</span>
        </div>}
        {sitePage === "home" ? <>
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
            <p>Authentication is not connected in this preview. Log out becomes available when a real session provider is integrated.</p>
            <button className="toolbar-button destructive-action" type="button" disabled aria-disabled="true"
              aria-label="Log out unavailable while authentication is disconnected" title="Authentication is not connected">
              <LogOut size={14} aria-hidden="true" /> Log out
            </button>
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
              <p>Open a project to explore its files and edit the sample code. Use Files to show the project files when you need them, and Preview to check desktop and mobile layouts.</p>
            </article>
            <article className="resource-panel">
              <h2>Preview limitations</h2>
              <p>AI generation, authentication, and publishing are not connected. Projects and edits are held in memory and reset when you reload.</p>
            </article>
          </>}
          {sitePage === "support" && <>
            <p className="resource-intro">Need help getting started? Visit <a href="#documentation">Documentation</a> for a walkthrough of the workspace.</p>
            <article className="resource-panel resource-panel-wide">
              <h2>Before you reload</h2>
              <p>This is a frontend preview. Copy any edits you want to keep before closing or refreshing the page.</p>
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
