"use client";

import { useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import {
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
  ExternalLink,
  Eye,
  FileCode2,
  Files,
  Folder,
  GitBranch,
  LayoutDashboard,
  LayoutGrid,
  Layers,
  type LucideIcon,
  Monitor,
  Play,
  Plus,
  Rocket,
  Search,
  Send,
  ShoppingCart,
  Smartphone,
  X,
  Zap,
} from "lucide-react";

const Editor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

type View = "welcome" | "projects" | "new-project" | "workspace" | "preview";

interface Project {
  name: string;
  description: string;
  icon: LucideIcon;
  branch: string;
  updated: string;
}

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

const monoFontFallback = '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace';

function getMonoFontFamily() {
  if (typeof window === "undefined") return monoFontFallback;
  const token = getComputedStyle(document.documentElement).getPropertyValue("--mono").trim();
  return token || monoFontFallback;
}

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

export default function WebxApp() {
  const [view, setView] = useState<View>("welcome");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [projectName, setProjectName] = useState("Acme Marketing Site");
  const [projectTitle, setProjectTitle] = useState("");
  const [createdProjects, setCreatedProjects] = useState<Project[]>([]);
  const [activeProjectDescription, setActiveProjectDescription] = useState("");
  const [search, setSearch] = useState("");
  const [prompt, setPrompt] = useState("");
  const [code, setCode] = useState(starterCode);
  const [activeFile, setActiveFile] = useState("page.tsx");
  const [terminalTab, setTerminalTab] = useState("Terminal");
  const [previewDevice, setPreviewDevice] = useState<"desktop" | "mobile">("desktop");
  const [toast, setToast] = useState("");

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(""), 2600);
    return () => window.clearTimeout(id);
  }, [toast]);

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

  const renderSidebar = () => (
    <aside className="sidebar">
      <div className="sidebar-header">
        <button className="brand" type="button" onClick={() => setView("welcome")} aria-label="WebX Studio home" title="WebX Studio">
          <span className="brand-mark" aria-hidden="true">
            <Code2 size={18} />
          </span>
          <span className="brand-name">WebX Studio</span>
        </button>
        <button
          className="sidebar-collapse-toggle"
          type="button"
          onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {sidebarCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>

      <nav className="sidebar-nav" aria-label="Main navigation">
        {navItems.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`nav-item ${view === id ? "active" : ""}`}
            aria-label={label}
            aria-current={view === id ? "page" : undefined}
            title={label}
            onClick={() => {
              if (id === "new-project") {
                setPrompt("");
                setProjectTitle("");
              }
              setView(id);
            }}
          >
            <Icon size={16} />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <div className="team-switcher" aria-label="Workspace">
        <span className="team-avatar" aria-hidden="true">W</span>
        <span className="team-name">Personal workspace</span>
      </div>
    </aside>
  );

  const renderWorkspaceTopbar = () => (
    <header className="workspace-topbar">
      <div className="breadcrumbs">
        <button type="button" onClick={() => setView("projects")}>Projects</button>
        <ChevronRight size={14} aria-hidden="true" />
        <button type="button" onClick={() => setView("workspace")}>{projectName}</button>
        {view === "workspace" && (
          <>
            <ChevronRight size={14} aria-hidden="true" />
            <span>app</span>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>{activeFile}</strong>
          </>
        )}
        {view === "preview" && (
          <>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>Live preview</strong>
          </>
        )}
      </div>
      <div className="topbar-actions">
        {view === "workspace" ? (
          <>
            <span className="status-pill"><span className="status-dot" aria-hidden="true" />Draft</span>
            <button type="button" className="toolbar-button" onClick={() => setView("preview")}>
              <Eye size={14} /> Preview
            </button>
            <button type="button" className="primary-button compact" disabled title="Publishing is not connected in this preview.">
              <Rocket size={14} /> Publish
            </button>
          </>
        ) : (
          <>
            <span className="status-pill"><span className="status-dot live" aria-hidden="true" />Local preview</span>
            <button type="button" className="primary-button compact" disabled title="Publishing is not connected in this preview.">
              <Rocket size={14} /> Publish
            </button>
          </>
        )}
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
            <div
              className="project-card"
              key={project.name}
              onClick={() => openProject(project.name, project.description)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  openProject(project.name, project.description);
                }
              }}
              role="button"
              tabIndex={0}
            >
              <div className="project-card-top">
                <span className="project-icon"><Icon size={18} /></span>
                <span className="project-card-open" aria-hidden="true">
                  Open <ChevronRight size={14} />
                </span>
              </div>
              <h3>{project.name}</h3>
              <p>{project.description}</p>
              <div className="project-card-meta">
                <span><GitBranch size={13} aria-hidden="true" /> {project.branch}</span>
                <span>Updated {project.updated}</span>
              </div>
            </div>
          );
        })}
        {filteredProjects.length === 0 && <div className="empty-search">No projects match “{search}”.</div>}
      </div>
    </div>
  );

  const renderWelcome = () => (
    <div className="page welcome-page">
      <div className="welcome-content">
        <p className="welcome-kicker">A workspace for building websites</p>
        <h1>
          Shape the site
          <span className="welcome-line"> you have in mind.</span>
        </h1>
        <p className="welcome-description">
          Start with a rough idea, write the first version, and see it take shape in one place.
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
            <Plus size={16} /> Start a project
          </button>
          <button type="button" className="secondary-button" onClick={() => setView("projects")}>
            <Folder size={16} /> Open projects
          </button>
        </div>
        <div className="welcome-proof" aria-label="What you can do here">
          <div className="proof-item">
            <span className="proof-mark" aria-hidden="true">01</span>
            <p>Write a brief in plain words.</p>
          </div>
          <div className="proof-item">
            <span className="proof-mark" aria-hidden="true">02</span>
            <p>Work in code when you need control.</p>
          </div>
          <div className="proof-item">
            <span className="proof-mark" aria-hidden="true">03</span>
            <p>Preview the result before you publish.</p>
          </div>
        </div>
      </div>
      <div className="welcome-aside" aria-hidden="true">
        <div className="aside-window">
          <div className="aside-window-bar">
            <span className="window-dots"><i /><i /><i /></span>
            <span className="window-title">studio-preview</span>
          </div>
          <div className="aside-window-body">
            <div className="aside-note">
              <span className="aside-note-label">Project brief</span>
              <p>A small site for a neighborhood studio. Classes, work, and a way to get in touch.</p>
            </div>
            <div className="aside-preview-card">
              <div className="aside-preview-top">
                <span>Home page</span>
                <span className="aside-status">Draft</span>
              </div>
              <div className="aside-headline">Make room for good work.</div>
              <div className="aside-line" />
              <div className="aside-line short" />
              <div className="aside-blocks">
                <div />
                <div />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  const renderNewProject = () => (
    <div className="page new-project-page">
      <div className="new-project-inner">
        <p className="page-kicker">New project</p>
        <h1>What are you building?</h1>
        <p className="page-lead">Give it a name and a short description. You can refine both later.</p>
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

  const renderFileTree = () => (
    <aside className="file-explorer">
      <div className="subpanel-heading">
        <span>Files</span>
      </div>
      <div className="tree-root">
        <ChevronDown size={14} aria-hidden="true" />
        <Folder size={14} aria-hidden="true" />
        {projectName.toLowerCase().replace(/[^a-z0-9]+/g, "-")}
      </div>
      <div className="tree-branch">
        <div className="tree-row folder-row"><ChevronDown size={14} aria-hidden="true" /><Folder size={14} aria-hidden="true" /> app</div>
        <div className="tree-branch nested">
          <div className="tree-row folder-row"><ChevronDown size={14} aria-hidden="true" /><Folder size={14} aria-hidden="true" /> (marketing)</div>
          <div className="tree-row file-row"><FileCode2 size={14} aria-hidden="true" /> layout.tsx</div>
          <button type="button" className={`tree-row file-row ${activeFile === "page.tsx" ? "selected" : ""}`} onClick={() => setActiveFile("page.tsx")}><FileCode2 size={14} aria-hidden="true" /> page.tsx</button>
          <div className="tree-row file-row"><Code2 size={14} aria-hidden="true" /> globals.css</div>
        </div>
        <div className="tree-row folder-row collapsed"><ChevronRight size={14} aria-hidden="true" /><Folder size={14} aria-hidden="true" /> components</div>
        <div className="tree-row folder-row collapsed"><ChevronRight size={14} aria-hidden="true" /><Folder size={14} aria-hidden="true" /> lib</div>
        <div className="tree-row folder-row collapsed"><ChevronRight size={14} aria-hidden="true" /><Folder size={14} aria-hidden="true" /> public</div>
        <div className="tree-row file-row"><Code2 size={14} aria-hidden="true" /> next.config.ts</div>
        <div className="tree-row file-row"><Code2 size={14} aria-hidden="true" /> package.json</div>
        <div className="tree-row file-row"><Code2 size={14} aria-hidden="true" /> tsconfig.json</div>
        <div className="tree-row file-row"><Files size={14} aria-hidden="true" /> README.md</div>
      </div>
      <div className="explorer-footer"><GitBranch size={13} aria-hidden="true" /> main <span className="footer-meta">saved</span></div>
    </aside>
  );

  const renderEditor = () => (
    <section className="code-workbench">
      <div className="editor-tabs">
        <div className="editor-tab"><FileCode2 size={14} aria-hidden="true" /> {activeFile}<X size={12} aria-hidden="true" /></div>
        <div className="editor-tab-spacer" />
      </div>
      <div className="monaco-wrap">
        <Editor
          height="100%"
          language={activeFile.endsWith(".css") ? "css" : "typescript"}
          theme="light"
          value={code}
          onChange={(value) => setCode(value || "")}
          options={{
            minimap: { enabled: false },
            fontSize: 13,
            lineHeight: 22,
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
    <div className="workbench-layout">
      {renderFileTree()}
      {renderEditor()}
      {renderChat()}
    </div>
  );

  const renderPreview = () => (
    <div className="preview-layout">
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
      <section className="live-preview">
        <div className="preview-tabs">
          <button type="button" className="selected"><Eye size={14} /> Preview</button>
          <button type="button" onClick={() => setView("workspace")}><Code2 size={14} /> Code</button>
          <div className="preview-tab-spacer" />
          <button type="button" className={`device-button ${previewDevice === "desktop" ? "selected" : ""}`} onClick={() => setPreviewDevice("desktop")}><Monitor size={14} /> Desktop</button>
          <button type="button" className={`device-button ${previewDevice === "mobile" ? "selected" : ""}`} onClick={() => setPreviewDevice("mobile")}><Smartphone size={14} /> Mobile</button>
        </div>
        <div className="browser-toolbar">
          <div className="address-bar"><span>http://localhost:3000</span><ExternalLink size={13} aria-hidden="true" /></div>
        </div>
        <div className="preview-viewport">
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
      </section>
    </div>
  );

  return (
    <div className={`studio-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      {renderSidebar()}
      <main className="main-content">
        {view === "welcome" && renderWelcome()}
        {view === "projects" && renderProjects()}
        {view === "new-project" && renderNewProject()}
        {view === "workspace" && <>{renderWorkspaceTopbar()}{renderWorkspace()}</>}
        {view === "preview" && <>{renderWorkspaceTopbar()}{renderPreview()}</>}
      </main>
      {toast && <div className="toast-message" role="status" aria-live="polite"><Check size={15} aria-hidden="true" /> {toast}</div>}
    </div>
  );
}
