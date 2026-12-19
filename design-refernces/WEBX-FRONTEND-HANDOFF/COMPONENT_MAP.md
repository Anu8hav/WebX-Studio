# WebX Studio — Component Map

This maps the current UI (all implemented in `src/App.tsx` with styles in `src/App.css`) to source locations, state dependencies, and recommended component boundaries for a Next.js migration.

## 1. Current source locations

| Area | Source |
|---|---|
| App bootstrap | `src/main.tsx` |
| Types/data/state/handlers/all UI | `src/App.tsx` |
| Global tokens/base/reset | `src/index.css` |
| All component/layout styles | `src/App.css` |
| HTML shell/fonts/meta | `index.html` |
| Static assets | `public/favicon.svg`, `public/icons.svg`, `src/assets/*` |

## 2. UI section map (as-is)

### Shell
| Section | Function/block in `App.tsx` | Key classes | State/props deps | Notes |
|---|---|---|---|---|
| App shell | `App` return | `.studio-shell`, `.main-content` | `sidebarCollapsed`, `view`, `toast` | Root layout; toggles collapsed class. |
| Sidebar | `renderSidebar()` | `.sidebar`, `.brand`, `.nav-item`, `.team-switcher` | `view`, `sidebarCollapsed`; actions `setView`, `setSidebarCollapsed`, `setPrompt`, `setProjectTitle` | Brand goes to welcome; nav to projects/new-project. |
| Toast | inline in return | `.toast-message` | `toast` | Fixed status; auto-dismiss via `useEffect`. |

### Views
| View | Function/block | Key classes | State deps | Primary actions |
|---|---|---|---|---|
| Welcome | `renderWelcome()` | `.welcome-page`, `.welcome-proof`, `.aside-window` | none (navigational only) | Start a project, Open projects. |
| Projects | `renderProjects()` | `.dashboard-page`, `.project-grid`, `.project-card` | `search`, `filteredProjects` | Search, New project, open project card. |
| New Project | `renderNewProject()` | `.new-project-page`, `.new-project-form` | `projectTitle`, `prompt` | Submit create project. |
| Workspace | `renderWorkspaceTopbar()` + `renderWorkspace()` | `.workspace-topbar`, `.workbench-layout`, `.file-explorer`, `.code-workbench`, `.chat-panel` | `projectName`, `activeFile`, `code`, `terminalTab`, `prompt`, `activeProjectDescription` | Breadcrumb nav, Preview, Publish (disabled), select file, edit code, switch terminal tab, send chat (stub). |
| Preview | `renderWorkspaceTopbar()` + `renderPreview()` | `.preview-layout`, `.preview-assistant`, `.live-preview`, `.mock-site` | `projectName`, `previewDevice`, `prompt` | Code/Preview tabs, device toggle, send chat (stub), Publish (disabled). |

### Workspace internals
| Section | Function/block | Key classes | State deps |
|---|---|---|---|
| Workspace topbar | `renderWorkspaceTopbar()` | `.workspace-topbar`, `.breadcrumbs`, `.status-pill` | `view`, `projectName`, `activeFile` |
| File explorer | `renderFileTree()` | `.file-explorer`, `.tree-row` | `projectName`, `activeFile` |
| Code editor | `renderEditor()` | `.code-workbench`, `.monaco-wrap`, `.terminal-panel`, `.code-statusbar` | `activeFile`, `code`, `terminalTab` |
| Chat panel | `renderChat()` | `.chat-panel`, `.chat-history`, `.chat-composer`, `.agent-execution` | `activeProjectDescription`, `prompt` |
| Preview assistant | inside `renderPreview()` | `.preview-assistant`, `.task-checklist` | `prompt` |
| Mock preview site | inside `renderPreview()` | `.mock-site*` | `previewDevice` |

## 3. State dependency matrix

| State | Read by | Written by |
|---|---|---|
| `view` | shell, sidebar active state, topbar, main content switch | brand/nav/buttons/openProject/createProject/preview-code toggles |
| `sidebarCollapsed` | shell class, toggle label/icon | collapse toggle |
| `projectName` | topbar, file tree root, open/create flows | `openProject`, `createProject` |
| `projectTitle` | new project input | input change, reset on nav/create |
| `createdProjects` | filtered list, duplicate check, openProject lookup | `createProject` |
| `activeProjectDescription` | workspace chat user message, `openProject` fallback lookup | `openProject`, `createProject` |
| `search` | projects filter input + empty state | input change |
| `prompt` | new project description, workspace composer, preview composer | description input, composers, reset on nav/start, cleared on create |
| `code` | Monaco editor | Monaco `onChange` |
| `activeFile` | breadcrumbs, tab, file-tree selected state, editor language | file tree button (`page.tsx`) |
| `terminalTab` | terminal tab selected/content | terminal tab buttons |
| `previewDevice` | preview frame class/device button state | device buttons |
| `toast` | toast render | `showToast`, auto-clear effect |

## 4. Recommended migration component boundaries

Target structure for Next.js (App Router example). Keep visual class names/markup close initially, then refactor.

```text
app/
  (studio)/
    layout.tsx                 # StudioShell + Sidebar
    page.tsx                   # Welcome view (or redirect)
    projects/page.tsx          # Projects view
    projects/new/page.tsx      # New project view
    projects/[projectId]/page.tsx        # Workspace (or /workspace)
    projects/[projectId]/preview/page.tsx
components/studio/
  StudioShell.tsx
  Sidebar.tsx
  WorkspaceTopbar.tsx
  Toast.tsx
  welcome/WelcomePage.tsx
  projects/ProjectsPage.tsx
  projects/ProjectCard.tsx
  projects/ProjectSearch.tsx
  new-project/NewProjectForm.tsx
  workspace/WorkspaceLayout.tsx
  workspace/FileExplorer.tsx
  workspace/CodeEditor.tsx        # client-only Monaco wrapper
  workspace/TerminalPanel.tsx
  workspace/AssistantPanel.tsx
  workspace/ChatComposer.tsx
  preview/PreviewLayout.tsx
  preview/PreviewAssistant.tsx
  preview/MockSitePreview.tsx
  preview/PreviewToolbar.tsx
lib/studio/
  types.ts                     # View/Project/etc.
  seed-projects.ts
  format.ts                    # slug helper
```

### Boundary rationale
- **`StudioShell` / `Sidebar`**: shared chrome; owns collapse + active route.
- **Route per view**: replaces `view` state with real URLs/deep links.
- **`ProjectCard` / `ProjectsPage`**: isolates grid/search/empty state.
- **`NewProjectForm`**: owns form validation/submission; avoid shared `prompt` leakage.
- **`WorkspaceLayout`**: composes file explorer/editor/chat; can become a server component shell with client islands.
- **`CodeEditor`**: must be `use client` and dynamically imported with `ssr: false` in Next.js.
- **`ChatComposer`**: reusable but should receive its own state/handler (do not share with new-project description).
- **`MockSitePreview`**: isolate hard-coded preview content so it can later be replaced by real preview.
- **`Toast`**: small client component / hook (`useToast`).

## 5. Suggested prop contracts (migration)

```ts
type Project = {
  id: string;              // add stable id (currently name is used as key/identity)
  name: string;
  description: string;
  iconKey: 'layers' | 'shopping-cart' | 'bar-chart-3' | 'book-open' | 'zap' | 'layout-grid';
  branch: string;
  updatedAt: string;       // ISO in real app; formatted for display
};

type WorkspaceState = {
  project: Project;
  activeFile: string;
  code: string;
  terminalTab: 'terminal' | 'output' | 'problems';
  previewDevice: 'desktop' | 'mobile';
};
```

Notes:
- Replace `icon: LucideIcon` (component function) with a serializable `iconKey` for data/API boundaries.
- Add stable `id`; current code uses `project.name` as key and duplicate check.
- Split `prompt` into `newProjectDescription` and `assistantDraftMessage`.

## 6. CSS migration map

| Current selector block | Suggested destination |
|---|---|
| `:root` tokens + reset | `app/globals.css` (or Tailwind theme + base) |
| `.studio-shell`, `.sidebar`, `.main-content` | `StudioShell` / layout CSS module |
| `.welcome-*`, `.aside-*` | `WelcomePage` module |
| `.dashboard-*`, `.project-*`, `.search-field` | `ProjectsPage` / `ProjectCard` module |
| `.new-project-*` | `NewProjectForm` module |
| `.workspace-topbar`, `.breadcrumbs` | `WorkspaceTopbar` module |
| `.file-explorer`, `.tree-*` | `FileExplorer` module |
| `.code-workbench`, `.editor-*`, `.terminal-*`, `.code-statusbar` | `CodeEditor`/`TerminalPanel` modules |
| `.chat-*`, `.agent-*`, `.composer-*` | `AssistantPanel`/`ChatComposer` modules |
| `.preview-*`, `.mock-*` | `PreviewLayout`/`MockSitePreview` modules |
| `.toast-*` | `Toast` module |
| responsive `@media` blocks | keep with owning components or in layout/global responsive layer |

## 7. High-risk coupling to untangle

1. **`prompt` shared across 3 inputs** (new project description, workspace composer, preview composer).
2. **`view` state drives everything** (no URLs). Migration to Next routes removes this but requires deciding URL structure.
3. **Project identity = name** (used as key + duplicate detection). Add IDs.
4. **Preview is disconnected from editor/project data** by design.
5. **All actions inside one component closure** — extract handlers/hooks when splitting.
