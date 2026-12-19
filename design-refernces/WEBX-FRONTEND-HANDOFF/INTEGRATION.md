# WebX Studio — Integration Guide (Next.js Site Studio Migration)

This document defines how to migrate this frontend into an **existing Next.js “Site Studio” application** while preserving visual fidelity. It is based on the current prototype source (`src/App.tsx`, `src/App.css`, `src/index.css`).

## 1. Migration goal

Port the WebX Studio UI into the host Next.js app as a cohesive feature/module without changing the look and behavior of the prototype, except where host-app integration requires it (routing, auth, data, real preview/runtime).

**Preserve:** layout, colors, typography, spacing, copy, component states, responsive behavior, and interaction affordances.
**Replace/integrate:** view-state routing, in-memory data, stubbed AI/publish/terminal/preview with real host services.

## 2. Current-state constraints (must understand before migrating)

- **Single-file UI**: all markup/state/handlers in `src/App.tsx` (~843 lines); styles in `src/App.css` (~1796 lines).
- **No router**: internal `view` state (`welcome | projects | new-project | workspace | preview`).
- **No persistence**: projects/edits are in-memory only.
- **Shared `prompt` state bug/risk**: New Project description and both chat composers share the same `prompt` state. Split this during migration.
- **Monaco is browser-only**: `@monaco-editor/react` must not SSR.
- **Preview is not real**: mock “Commonplace” site is hard-coded; it does not render editor code or project output.
- **Stubbed actions**: AI send, Publish, terminal commands, preview external-link action.

## 3. Recommended route mapping (Next.js App Router)

Adapt to the host app’s conventions; keep URLs stable and deep-linkable.

| Current view state | Suggested route | Notes |
|---|---|---|
| `welcome` | `/studio` (or `/studio/welcome`) | Landing/entry. |
| `projects` | `/studio/projects` | Project list + search query (`?q=` optional). |
| `new-project` | `/studio/projects/new` | Form; POST/create then redirect. |
| `workspace` | `/studio/projects/[projectId]` | Main editor workspace. |
| `preview` | `/studio/projects/[projectId]/preview` | Preview mode; can also be a workspace sub-tab. |

Also support:
- Brand click -> `/studio`.
- Sidebar nav -> `/studio/projects` and `/studio/projects/new`.
- Project card open -> `/studio/projects/[projectId]`.
- Workspace “Preview” button -> `/studio/projects/[projectId]/preview`.
- Preview “Code” button -> `/studio/projects/[projectId]`.

## 4. Component/module decomposition

Create a feature boundary, e.g. `features/site-studio/` or `app/(studio)/studio/`.

```text
features/site-studio/
  components/
    StudioShell.tsx            # client (sidebar collapse state)
    Sidebar.tsx                # client
    WorkspaceTopbar.tsx
    Toast.tsx                  # client
    WelcomeView.tsx
    ProjectsView.tsx
    NewProjectForm.tsx         # client
    WorkspaceView.tsx          # client composition
    FileExplorer.tsx
    CodeEditorPane.tsx         # client, dynamic import Monaco
    TerminalPanel.tsx
    AssistantPanel.tsx
    PreviewView.tsx
    MockSitePreview.tsx        # keep as static fallback until real preview exists
  lib/
    types.ts
    seed-projects.ts
    slug.ts
  styles/
    studio.css                 # port of index.css tokens + App.css (scoped/prefixed)
```

Migration strategy:
1. **Port as-is first**: copy JSX structure and CSS with a `.studio-shell` namespace to preserve fidelity.
2. **Split by view/component** without changing class names.
3. **Replace state routing with Next routes**.
4. **Wire real data/services** behind the same UI slots.

## 5. Styling integration (visual fidelity)

### Tokens
- Move `src/index.css` `:root` tokens into the studio scope. Prefer scoping under `.studio-shell` (already used) to avoid leaking into the host app.
- Keep exact values (see `DESIGN_SYSTEM.md`).

### Fonts
- Preferred: `next/font/google` for IBM Plex Sans and IBM Plex Mono.
  - Sans weights: 400, 500, 600.
  - Mono weights: 400, 500.
- Apply font variables to the studio shell so the host app’s fonts are not affected.

### CSS
- Port `src/App.css` with minimal selector changes. Keep class names to reduce visual drift.
- Preserve responsive breakpoints exactly: 1280px, 1120px, 860px, 640px.
- Preserve `prefers-reduced-motion` block.
- Preserve focus-visible outline: `2px solid var(--accent)` with offset 2px.

### Avoid
- Do not replace with Tailwind utility rewrites in the first pass unless you map 1:1. Fidelity risk is high.
- Do not globalize reset rules (`*`, `body`, `#root`) — scope them to `.studio-shell`.

## 6. Client/server boundaries

| Component | Must be client? | Reason |
|---|---:|---|
| `StudioShell` / `Sidebar` | Yes | collapse state, navigation interactions. |
| `WelcomeView` | Optional | mostly static; buttons can be Links. |
| `ProjectsView` | Yes (or split) | search filter state; list can be server-provided. |
| `NewProjectForm` | Yes | controlled form + submit. |
| `WorkspaceView` | Yes | editor state, tabs, composer. |
| `CodeEditorPane` (Monaco) | Yes, **no SSR** | Monaco depends on browser APIs. |
| `PreviewView` | Yes | device toggle/composer state. |
| `Toast` | Yes | timeout/effect. |

Monaco example:

```tsx
'use client';
import dynamic from 'next/dynamic';
const MonacoEditor = dynamic(() => import('@monaco-editor/react'), { ssr: false });
```

## 7. Data & state migration

### Project model
Current:
```ts
interface Project { name; description; icon: LucideIcon; branch; updated; }
```
Recommended:
```ts
type Project = {
  id: string;
  name: string;
  description: string;
  iconKey: 'layers' | 'shopping-cart' | 'bar-chart-3' | 'book-open' | 'zap' | 'layout-grid';
  branch: string;
  updatedAt: string; // ISO
};
```

### State to split
- `prompt` (shared today) -> `newProjectDescription` and `assistantDraft` (per view/context).
- `view` -> route.
- `createdProjects` in-memory -> host project store/API.
- `code` in-memory -> file/document API or local draft persistence.

### Persistence (recommended)
- Minimum: persist created projects and drafts in localStorage keyed by project id (if backend not ready).
- Proper: host API for projects/files/chat/preview/build.

## 8. Feature wiring map

| UI element | Current behavior | Migration target |
|---|---|---|
| Search projects | local filter | local filter over server-fetched list; optional query param. |
| New project submit | local validation + in-memory create | create project via host API/action; redirect to workspace. |
| Open project card | sets local active project | navigate to `/studio/projects/[id]`. |
| File tree | static; only `page.tsx` selectable | real project file tree; load file contents. |
| Editor | local `code` state, TS only | per-file content, language by extension, save/autosave. |
| Terminal tabs | static messages | real build/log/problem stream (or keep explicit placeholder). |
| Assistant send | toast "not connected" | host AI/chat endpoint + streaming; keep disabled state when unavailable. |
| Publish | disabled | host publish/deploy action with real status. |
| Preview | hard-coded mock site | real preview iframe/runtime URL for project; keep mock as fallback when unavailable. |
| Device toggle | local frame width class | keep; apply to real preview iframe/container. |
| Breadcrumbs | local view switches | Next `<Link>`s. |

## 9. Visual fidelity checklist

- [ ] IBM Plex Sans/Mono loaded and applied.
- [ ] Color tokens match exactly.
- [ ] Sidebar width 240px / collapsed 72px.
- [ ] Topbar 56px, subpanel headers 44px, button heights 40/36px.
- [ ] Borders use `--line` / `--line-strong` (no heavier defaults).
- [ ] Welcome H1 clamp/line-height/letter-spacing preserved.
- [ ] Project cards: 3/2/1 columns at breakpoints.
- [ ] Workspace grid: 240/1fr/360 (desktop), collapses at 1120/640.
- [ ] Preview dark canvas `#1a2a38` with light mock frame.
- [ ] Toast position/animation timing (2.6s) preserved.
- [ ] Focus-visible outline preserved.
- [ ] Reduced-motion media query preserved.

## 10. Accessibility / quality fixes to include during migration

- Make icon-only collapsed sidebar still expose accessible names (already has `aria-label`/`title`).
- Ensure route changes manage focus (heading/main focus on navigation).
- Make preview "External link" and tab-close icons real buttons or remove affordance.
- Avoid sharing `prompt` state across unrelated forms.
- Add keyboard-visible active state for Links (Next `<Link>` styled as buttons).
- Verify contrast after token scoping (current palette is modest contrast; preserve as-is unless host requires changes).

## 11. Known gaps / honest limitations

- No real backend, auth, persistence, file system, AI, build, or publish.
- Preview does not reflect code.
- Project metadata (updated/branch/saved) is static.
- `axios` is unused; `src/assets/*` and `public/icons.svg` are unused by current UI.
- Repo root README is default Vite boilerplate, not product documentation.
- Mobile 390x844 layout makes the workspace topbar actions cramped (observed during screenshot capture; Preview button was programmatically clicked for the mobile-preview capture because the workbench overlapped the topbar in that cramped layout). This is a real responsive limitation to address in migration.

## 12. Suggested migration order

1. Add `/studio` route + `StudioShell` + scoped tokens/CSS.
2. Port Welcome/Projects/New Project as routes with static seed data.
3. Port Workspace/Preview with client-only Monaco and existing mock preview.
4. Split shared state (`prompt`) and introduce project IDs.
5. Wire real project/file APIs.
6. Wire real preview/runtime.
7. Wire AI/publish/terminal integrations behind feature flags.
8. Remove dead assets/deps and add tests.
