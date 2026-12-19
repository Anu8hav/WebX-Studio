# WebX Studio — Exhaustive Context

> Source of truth: the repository code. No application source files were modified for this handoff. This document describes the code as it exists.

## 1. Product summary

**WebX Studio** is a frontend-only prototype of a website-building workspace. It presents a small product flow:

1. Land on a welcome page.
2. Browse existing projects or start a new one.
3. Describe a project (name + brief) and "create" it locally.
4. Work in a 3-pane workspace (file tree + Monaco code editor + assistant/chat panel) with a terminal area.
5. Switch to a preview view that shows a **static sample marketing site** in desktop/mobile frames.

The prototype is intentionally honest about what is not connected: AI is not connected, publishing is not connected, and terminal/runtime commands are not connected.

## 2. Tech stack & runtime

| Layer | Details |
|---|---|
| Framework | React 19 (`react@^19.3.1`, `react-dom@^19.3.1`) |
| Language | TypeScript `~6.0.3` (strict, `noEmit`, bundler module resolution) |
| Bundler/dev server | Vite `^8.4.3` (`@vitejs/plugin-react@^6.3.1`) |
| Editor | `@monaco-editor/react@^4.7.0` (Monaco Editor React wrapper) |
| Icons | `lucide-react@^1.94.0` |
| HTTP client | `axios@^1.22.0` **installed but unused in `src/`** |
| Linting | ESLint 10 + `typescript-eslint` + `react-hooks` + `react-refresh` |
| Styling | Plain CSS (`src/index.css` for tokens/base, `src/App.css` for all component/layout styles). No Tailwind, no CSS modules, no CSS-in-JS. |
| Fonts | Google Fonts: IBM Plex Sans (400/500/600) and IBM Plex Mono (400/500). Loaded via `<link>` in `index.html`. |
| Package manager | npm (lockfile present: `package-lock.json`). |

### Scripts (`package.json`)
- `npm run dev` — start Vite dev server.
- `npm run build` — `tsc -b && vite build`.
- `npm run lint` — `eslint .`.
- `npm run preview` — preview production build.

### Dev/build notes
- Vite config (`vite.config.ts`) enables `devtools` for serve only (`apply: 'serve'`) and uses `@vitejs/plugin-react`.
- `tsconfig.app.json`: strict, `target ES2026`, `jsx: react-jsx`, `noUnusedLocals/Parameters` enabled.
- No router, no state library, no test setup, no env vars, no API layer.

## 3. Repository / file map

```text
/ (repo root)
├── index.html                 # HTML shell, meta, font links, root div
├── package.json               # deps/scripts (name: "frontend")
├── package-lock.json
├── vite.config.ts
├── eslint.config.js
├── tsconfig.json              # references app + node configs
├── tsconfig.app.json
├── tsconfig.node.json
├── .gitignore                 # node_modules, dist, logs, editor files
├── .opencode/
├── public/
│   ├── favicon.svg            # app favicon (gold chevrons on dark rounded rect)
│   └── icons.svg              # (present; not referenced by app code)
├── src/
│   ├── main.tsx               # React bootstrap (StrictMode)
│   ├── App.tsx                # ALL application UI + state + data (single file)
│   ├── App.css                # ALL app styles (~1796 lines)
│   ├── index.css              # design tokens + base/reset (~76 lines)
│   └── assets/
│       ├── hero.png           # present, not referenced by App.tsx
│       ├── black-hole-background.webp  # present, not referenced by App.tsx
│       ├── react.svg          # Vite template asset, unused
│       └── vite.svg           # Vite template asset, unused
└── README.md                  # default Vite template README (NOT product docs)
```

## 4. Application architecture

### Entry
- `index.html` mounts `#root` and loads `/src/main.tsx`.
- `src/main.tsx` renders `<App />` inside `React.StrictMode` and imports `index.css`.

### Routing model
- **No URL router.** Navigation is controlled by a single `view` state in `App.tsx`:
  ```ts
  type View = "welcome" | "projects" | "new-project" | "workspace" | "preview";
  ```
- Sidebar nav exposes only `projects` and `new-project`. `welcome` is reached via the brand button. `workspace`/`preview` are reached by project creation/opening/preview toggles.

### Single-component structure
`App.tsx` exports one `App` component containing:
- type definitions (`View`, `Project`)
- static seed data (`projects`, `navItems`, `starterCode`)
- all state (`useState`/`useMemo`/`useEffect`)
- action handlers
- inline render helpers (`renderSidebar`, `renderWorkspaceTopbar`, `renderWelcome`, `renderProjects`, `renderNewProject`, `renderFileTree`, `renderEditor`, `renderChat`, `renderWorkspace`, `renderPreview`)
- final shell composition.

There are no custom hooks, no context providers, no separate component files, no tests.

## 5. Data model

```ts
type View = "welcome" | "projects" | "new-project" | "workspace" | "preview";

interface Project {
  name: string;
  description: string;
  icon: LucideIcon;   // lucide-react icon component
  branch: string;     // display only (always "main")
  updated: string;    // display only ("12 min ago", "just now", etc.)
}
```

Seed projects (hard-coded in `App.tsx`):
1. Acme Marketing Site — "A marketing site for a small team..." — `Layers` — main — 12 min ago
2. ShopKit — online shop — `ShoppingCart` — main — 1 hr ago
3. Analytics Dashboard — `BarChart3` — main — 3 hr ago
4. Docs Hub — `BookOpen` — main — 6 hr ago
5. SaaS Starter — `Zap` — main — 1 day ago
6. Portfolio v2 — `LayoutGrid` — main — 2 days ago

## 6. State inventory (all in `App`)

| State | Type / initial | Purpose |
|---|---|---|
| `view` | `View`, `"welcome"` | Active screen. |
| `sidebarCollapsed` | `boolean`, `false` | Collapses sidebar to icon rail. |
| `projectName` | `string`, `"Acme Marketing Site"` | Active project name shown in workspace/preview breadcrumbs & file tree root. |
| `projectTitle` | `string`, `""` | Controlled input for New Project name. |
| `createdProjects` | `Project[]`, `[]` | Session-only projects created via form; prepended to seeded list. |
| `activeProjectDescription` | `string`, `""` | Brief shown in workspace chat "user message". |
| `search` | `string`, `""` | Projects search filter. |
| `prompt` | `string`, `""` | Shared text state used by New Project description AND chat/preview composer inputs (note the coupling). |
| `code` | `string`, `starterCode` | Monaco editor content. |
| `activeFile` | `string`, `"page.tsx"` | Selected file name in editor tab / file tree. |
| `terminalTab` | `"Terminal" \| "Output" \| "Problems"` (string), `"Terminal"` | Active terminal panel tab. |
| `previewDevice` | `"desktop" \| "mobile"`, `"desktop"` | Preview frame mode. |
| `toast` | `string`, `""` | Transient status message (auto-clears after 2600ms). |

Derived:
- `filteredProjects = [...createdProjects, ...projects].filter(name+description includes search, case-insensitive)`.

## 7. Views & functional behavior

### 7.1 Welcome (`view === "welcome"`)
- Kicker: "A workspace for building websites".
- H1: "Shape the site / you have in mind." (second line muted).
- Description paragraph.
- Actions: **Start a project** (resets `prompt`/`projectTitle`, goes to `new-project`) and **Open projects** (goes to `projects`).
- 3 proof items (01–03): write brief / work in code / preview before publish.
- Right-side decorative "aside window" showing a sample brief + draft preview card. Purely static (aria-hidden).
- No data dependencies.

### 7.2 Projects (`view === "projects"`)
- Heading + "Pick up where you left off..." lead.
- Search input (`aria-label="Search projects"`) filters by name+description.
- "New project" button (resets prompt/title, navigates to `new-project`).
- Project grid cards (3-col desktop) showing icon, name, description, branch, updated, "Open" affordance.
- Card interaction: click or keyboard Enter/Space opens project (`openProject(name, description)` sets active project + description, navigates to `workspace`).
- Empty state: `No projects match “{search}”.` when filter yields none.
- Created projects appear before seeded projects.

### 7.3 New project (`view === "new-project"`)
- Form (name + description, both required; description `minLength={10}`, name `maxLength={60}`).
- On submit: validates non-empty trimmed values and duplicate name (case-insensitive across created+seeded). On failure shows toast. On success creates local `Project` (`icon: Layers`, `branch: main`, `updated: "just now"`), prepends to `createdProjects`, sets active project, clears form, navigates to `workspace`.
- Note under form: "This creates a local project in this preview. AI and publishing are not connected yet."
- **No persistence**; refresh loses created projects.

### 7.4 Workspace (`view === "workspace"`)
Composed of `renderWorkspaceTopbar()` + `renderWorkspace()`.

**Topbar**
- Breadcrumbs: `Projects` (button) > `{projectName}` (button) > `app` > `{activeFile}`. (Also supports Preview breadcrumb variant.)
- Status pill: `Draft` (gray dot).
- Actions: `Preview` (navigates to preview), `Publish` (disabled, title "Publishing is not connected in this preview.").

**File explorer (left)**
- Static tree rooted at project-name slug (`projectName.toLowerCase().replace(/[^a-z0-9]+/g, '-')`).
- Shows `app/(marketing)/layout.tsx`, `page.tsx` (selectable button; selected state), `globals.css`, collapsed `components/lib/public` folders, and config files. Only `page.tsx` is interactive (sets `activeFile`); others are visual only.
- Footer: `main` + `saved` (static).

**Editor (center)**
- Monaco Editor (`@monaco-editor/react`) with light theme, TS language by default (`css` when activeFile ends with `.css`), value bound to `code` state.
- Options: minimap off, fontSize 13, lineHeight 22, IBM Plex Mono, line numbers min chars 3, no scrollBeyondLastLine, padding top 16, line highlight on.
- Tab shows `{activeFile}` with a decorative X icon (no close behavior).
- Terminal panel below editor: tabs `Terminal | Output | Problems` (Problems shows `0` badge). Each tab renders a static placeholder message.
- Status bar: hard-coded `Ln 15, Col 13`, `TypeScript`, `UTF-8` (not wired to editor).

**Chat/Assistant panel (right)**
- Header: "Assistant" / "Not connected".
- Shows user message = `activeProjectDescription` or fallback "Describe what you'd like to work on.".
- Assistant message: "AI is not connected in this preview..." (static).
- "A typical build" card with 4 static steps (Plan/Design/Build/Review) — illustrative only.
- Composer textarea (`Message WebX Studio`, bound to shared `prompt` state) + send button. Send shows toast: "Describe what you want to build first." when empty, else "AI chat isn't connected yet. Your message wasn't sent."

### 7.5 Preview (`view === "preview"`)
Composed of topbar + `renderPreview()`.

**Topbar (preview variant)**
- Breadcrumbs: Projects > {projectName} > `Live preview`.
- Status: `Local preview` (green-ish dot).
- Publish disabled.

**Preview assistant (left)**
- "Notes" panel with two static messages explaining sample preview / no AI.
- Checklist: "Sample landing page" (check), "Desktop and mobile views" (check), "Live runtime not connected" (current/activity icon).
- Same composer/send behavior as workspace (shares `prompt` state).

**Live preview (right)**
- Tabs: `Preview` (selected), `Code` (returns to workspace). Device toggles: `Desktop` / `Mobile` (sets `previewDevice`).
- Browser toolbar shows static address `http://localhost:3000` + external-link icon (decorative).
- Viewport renders a **hard-coded mock site** ("Commonplace" / "A calmer place to run the work.") with nav, hero, dashboard card, chart bars, and 3 feature columns. This is **not** generated from the editor code or project data.
- `mobile` class narrows mock site to `max-width: 420px`.

## 8. Shared/global behaviors

- **Sidebar**: brand click -> welcome. Nav items: Projects, New project. Active nav highlighted. Collapse toggle switches labels/brand text off and shrinks sidebar (`sidebar-collapsed` class; 72px). "Personal workspace" footer with "W" avatar.
- **Toast**: fixed bottom-right, auto-dismiss after 2600ms (`useEffect` timeout). Used for validation/errors and disconnected-feature notices. `role="status" aria-live="polite"`.
- **Keyboard**: project cards support Enter/Space. Buttons/inputs have visible focus outlines (`:focus-visible`).
- **Responsive**: sidebar becomes icon rail at <=860px; grids collapse; workspace/preview stack; topbar wraps; mock site adapts. (See DESIGN_SYSTEM.md.)

## 9. Implemented vs simulated vs disconnected vs missing

### Implemented (real, local)
- View switching/navigation across all 5 views.
- Sidebar collapse/expand.
- Project search filtering (case-insensitive, name+description).
- New project form validation (required, minLength, duplicate-name check).
- Creating a local project and opening it in workspace.
- Opening seeded projects into workspace/preview.
- Monaco editor rendering and local code editing (in-memory).
- File tree selection for `page.tsx` (visual selection state); active file name reflected in tab/breadcrumb.
- Terminal tab switching (Terminal/Output/Problems static content).
- Preview device toggle (desktop/mobile frame width).
- Toast notifications with auto-dismiss.
- Responsive layout behavior.
- Accessible labels/roles on key controls (nav, search, cards, buttons, composer).

### Simulated / static (looks real but not wired)
- File tree (only `page.tsx` selectable; no real file system, no other file contents).
- Breadcrumb file path (`app/{activeFile}` fixed structure).
- Editor status bar (`Ln 15, Col 13`, language/encoding fixed).
- "Draft" / "Local preview" / "saved" / branch indicators.
- "A typical build" steps in chat.
- Preview "browser" chrome/address bar (`localhost:3000`).
- Entire "Commonplace" preview site content (hard-coded JSX/CSS, not project output).
- Project `updated` timestamps and branch values.

### Disconnected (explicitly stubbed in UI)
- AI assistant/chat sending (no backend/model). Send shows toast.
- Publishing (`Publish` disabled).
- Terminal execution / build output / problem diagnostics (placeholder text).
- External link in preview address bar (no navigation/action).
- "Get started/Try it/See how it works" inside mock preview are styled spans, not actions.

### Missing / not implemented
- No routing/URLs/deep links/browser history.
- No persistence (localStorage/API/db) — all state resets on refresh.
- No real project CRUD beyond in-session create + open.
- No file create/rename/delete; no multi-file editing.
- No auth/users/workspaces/teams (workspace label is static).
- No real preview rendering of editor code.
- No code execution, build, or error checking.
- No API integration (axios unused).
- No tests.
- No accessibility audit beyond basic labels/roles/keyboard on cards.
- `src/assets/*` and `public/icons.svg` are unused by the app UI.

## 10. Styling & design system (summary)

See `DESIGN_SYSTEM.md` for full token/table detail. Key points:
- Palette: parchment background `#e4e1d0`, deep navy text/accent `#203850`, muted secondary/muted grays; dark preview viewport `#1a2a38`.
- Typography: IBM Plex Sans (UI) + IBM Plex Mono (code/meta).
- Radius: 10px / 8px / 6px; subtle shadow.
- Light color scheme (`color-scheme: light`).

## 11. Known issues / migration risks (observed)

- **Single-file monolith**: all state/UI in `App.tsx` (~843 lines) and all styles in one `App.css` (~1796 lines) — must be decomposed for Next.js integration.
- **Shared `prompt` state** is used by New Project description *and* both chat composers; this can leak text between views (migration should split state).
- **No router**: view state is ephemeral; Next.js migration needs route mapping.
- **Monaco + SSR**: `@monaco-editor/react` requires client-only rendering in Next.js.
- **Hard-coded preview**: preview does not reflect project/code; migrating "real preview" is a product decision, not a port.
- **Disabled/non-functional controls**: Publish, editor tab close icon, file-tree items except `page.tsx`, address-bar external link.
- **Package name** is generic (`frontend`); README is boilerplate Vite template.
- **`axios` unused**; some assets unused.
- **Accessibility gaps**: no skip link, no focus trap/management on view changes, mobile collapsed-sidebar behavior is CSS-forced at <=860px (toggle still shown), some icon-only meaning relies on visual context.

## 12. How to run locally

```bash
npm install
npm run dev -- --host 127.0.0.1 --port 4173
# open http://127.0.0.1:4173/
```

Production build:
```bash
npm run build
npm run preview
```
