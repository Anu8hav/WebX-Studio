# WebX → Site Studio frontend migration report

Date: 2026-12-19  
Branch: `feat/frontend-refinement`  
Target baseline: `9563ce7` (`docs: add WebX frontend handoff and visual references`; tag `backup-before-webx-migration`)  
WebX source: `/Users/sheen/webx-source`, detached commit `b3eb568` (`Add Webx Studio frontend`), treated as read-only  
Official product name: **Site Studio**. **WebX Studio** is the original frontend implementation authored by Sheen and is preserved as the active visual baseline inside the UI.

All changes are uncommitted for manual review. No branch, merge, push, reset, or WebX source modification was performed.

## 1. Scope and result

The WebX Vite/React single-page prototype was ported into the existing Next.js 16 App Router frontend as a client-side feature module. Visual and behavioral parity was prioritized over refactoring. The official product name remains Site Studio in metadata, while the original WebX Studio brand, copy, state-driven navigation, simulated services, CSS cascade, and responsive behavior are preserved in the active UI.

The previous Next.js screen components, theme infrastructure, API contracts, utilities, UI primitives, and route files were retained. Tailwind preflight and the `next-themes` provider were disabled in the active application rather than deleted.

## 2. Files imported, added, modified, and retained

### Imported from WebX source

| WebX source | Target location | Adaptation |
|---|---|---|
| `src/App.tsx` | `frontend/src/components/webx/WebxApp.tsx` | Converted to a `"use client"` component; Vite bootstrap removed; Monaco loaded via `next/dynamic(..., { ssr: false })`; IBM Plex Mono token resolved for Monaco. |
| `src/index.css` | `frontend/src/components/webx/webx-tokens.css` | Copied verbatim; loaded globally from the root layout. |
| `src/App.css` | `frontend/src/components/webx/webx-app.css` | Copied verbatim; loaded globally from the root layout. |
| `public/favicon.svg` | `frontend/public/favicon.svg` | Copied and referenced in metadata. |
| `public/icons.svg` | `frontend/public/icons.svg` | Copied for asset parity. |
| `src/assets/*` | `frontend/src/assets/webx/` | All four source assets copied (`black-hole-background.webp`, `hero.png`, `react.svg`, `vite.svg`), even where not currently referenced by JSX. |
| `index.html` font/meta setup | `frontend/src/app/layout.tsx`, `frontend/public/fonts/` | Local IBM Plex Sans/Mono TTFs added; metadata/title and `theme-color` adapted to Next.js. |

### Added in this migration

- `frontend/src/components/webx/webx-fonts.css` — maps `next/font/local` variables onto the original WebX `--font` and `--mono` tokens.
- `frontend/src/app/globals.legacy.css` — archived copy of the pre-migration Tailwind/token `globals.css`; retained, not imported.
- `frontend/public/fonts/` — five locally bundled IBM Plex TTF files (Sans 400/500/600, Mono 400/500).
- `docs/webx-migration/screenshots/` — 19 migrated screenshots matching the reference manifest.
- `docs/webx-migration/{browser-errors,layout-metrics,functional-checks,visual-diff}.json` — verification artifacts.
- `docs/WEBX_MIGRATION_REPORT.md` — this report.

### Modified

- `frontend/src/app/layout.tsx` — local IBM Plex fonts, WebX CSS imports, Site Studio metadata/`theme-color`, no active `ThemeProvider`.
- `frontend/src/app/globals.css` — reduced to minimal base rules; Tailwind preflight/theme imports removed to protect the WebX cascade.
- `frontend/src/app/page.tsx` — renders `WebxApp`.
- `frontend/src/app/projects/page.tsx`
- `frontend/src/app/projects/[projectId]/plan/page.tsx`
- `frontend/src/app/projects/[projectId]/workspace/page.tsx` — route contracts preserved; active UIs temporarily render the WebX flow instead of the legacy screens.

### Retained, not deleted

- `frontend/src/lib/api/contracts.ts`, `frontend/src/lib/api/client.ts`, `frontend/src/lib/utils.ts`.
- `frontend/src/components/layout/site-header.tsx`, `project/*`, `workspace/*`, `theme-provider.tsx`, and `components/ui/*`.
- Tailwind, `next-themes`, and other existing packages remain installed but are inactive in the active WebX UI.

## 3. Dependency changes

No `package.json` dependency versions were added, removed, or changed.

- Reused existing `@monaco-editor/react`, `monaco-editor`, `lucide-react`, `next`, `react`, and `react-dom`.
- `axios` was not added because WebX does not import it.
- `next/font/google` was avoided; local font files were used so builds do not depend on Google Fonts network access and typography matches the reference.
- Tailwind and theme packages remain in the manifest for future reuse but their active global styles/provider are disabled.

## 4. Framework adaptations

1. **Entry point**: Vite `main.tsx`/`createRoot` was replaced by an App Router page rendering `WebxApp`.
2. **Client boundary**: `WebxApp` is a client component; all view state, project state, search, toasts, and simulated handlers stay in memory exactly as WebX did.
3. **Monaco**: dynamically imported with `ssr: false` to avoid SSR/browser-global errors. The editor font family is read from the resolved WebX `--mono` token so Monaco uses the same local IBM Plex Mono as the rest of the UI.
4. **CSS cascade**: WebX token and component CSS are imported globally after the minimal `globals.css`. Tailwind preflight is not imported, preventing resets from changing WebX spacing, borders, buttons, or typography.
5. **Fonts**: `next/font/local` loads IBM Plex Sans/Mono from `public/fonts`; `webx-fonts.css` maps them to the original token names.
6. **Routing**: WebX still uses internal `view` state rather than URLs. Legacy route paths remain available and return the WebX flow during the migration window.
7. **Naming**: metadata and product-facing framing remain Site Studio; the original WebX Studio brand and copy inside the prototype are preserved verbatim.

## 5. Verification performed

### Commands

Run in `frontend/`:

| Check | Result |
|---|---|
| `npm run lint` | Passed, no errors/warnings. |
| `npx tsc --noEmit` | Passed, exit 0. |
| `npm run build` | Passed. Next.js 16.5.3/Turbopack; 7 routes generated; `/`, `/projects`, `/_not-found` static; plan/workspace use partial prerender. |

### Runtime

- Dev server: `npm run dev -- --hostname 127.0.0.1 --port 3000`; HTTP 200 on `/`.
- Production smoke: `next start --hostname 127.0.0.1 --port 3100`; HTTP 200 on `/` and `/projects/demo/plan`; brand rendered as `WebX Studio`; IBM Plex fonts loaded; Monaco mounted after project creation; zero console errors.
- Browser automation: Chrome via Playwright 1.66.1.
- Viewports: desktop 1920×1080 at DPR 1; mobile 390×844 at DPR 3.
- `document.fonts.ready` was awaited before every capture; `.monaco-editor` was awaited on workspace states.
- Console/page errors: `[]` in `docs/webx-migration/browser-errors.json`.
- Console warnings during functional checks: 0.

### Functional checks

`docs/webx-migration/functional-checks.json` records **15 passed / 0 failed**:

- Site Studio metadata and WebX brand render.
- Local IBM Plex fonts load and map to WebX tokens.
- Projects list shows 6 seeded projects; empty search message appears.
- Empty project form is blocked by native required-field validation.
- Valid project creation opens workspace with saved brief, breadcrumb, and Monaco.
- Monaco uses local IBM Plex Mono.
- File row selection updates active file/editor tab.
- Terminal, Output, and Problems tabs show the original honest placeholder content.
- Empty assistant submit shows the original toast.
- Preview → Mobile → Desktop → Code toggles work.
- Sidebar collapse/expand toggles the original class.
- Seeded project opens from Projects.
- `/projects`, `/projects/demo/plan`, and `/projects/demo/workspace` all serve the WebX flow.
- No horizontal overflow across welcome, projects, new-project, workspace, and preview at 390×844.
- Mobile device toggle applies its selected class.

### Visual comparison

All 19 states were captured at the exact reference dimensions and compared to the handoff screenshots. `docs/webx-migration/visual-diff.json` contains full per-file metrics. “Exact” means byte-identical RGBA pixels. “Tolerant” allows a maximum per-channel delta of 12/255, mainly accounting for font antialiasing and Monaco text rasterization.

| Screenshot | Exact | Tolerant | Mean channel delta |
|---|---:|---:|---:|
| 01-welcome-desktop-1920x1080.png | 97.29% | 99.74% | 0.19 |
| 02-projects-desktop-1920x1080.png | 97.99% | 99.46% | 0.29 |
| 03-projects-empty-search-desktop-1920x1080.png | 98.87% | 99.81% | 0.15 |
| 04-new-project-desktop-1920x1080.png | 98.55% | 99.82% | 0.14 |
| 05-new-project-filled-desktop-1920x1080.png | 98.52% | 99.63% | 0.31 |
| 06-workspace-newly-created-project-desktop-1920x1080.png | 97.45% | 99.35% | 0.34 |
| 07-workspace-terminal-output-desktop-1920x1080.png | 97.42% | 99.33% | 0.35 |
| 08-workspace-terminal-problems-desktop-1920x1080.png | 97.44% | 99.33% | 0.35 |
| 09-preview-desktop-1920x1080.png | 96.18% | 99.54% | 0.27 |
| 10-preview-mobile-toggle-desktop-1920x1080.png | 97.32% | 99.71% | 0.20 |
| 11-sidebar-collapsed-preview-desktop-1920x1080.png | 97.37% | 99.72% | 0.19 |
| 12-workspace-sidebar-collapsed-desktop-1920x1080.png | 97.50% | 99.35% | 0.34 |
| 13-workspace-existing-project-desktop-1920x1080.png | 97.63% | 99.70% | 0.16 |
| 14-welcome-mobile-390x844.png | 95.64% | 99.50% | 0.67 |
| 15-projects-mobile-390x844.png | 96.81% | 99.49% | 0.66 |
| 16-new-project-mobile-390x844.png | 96.36% | 99.44% | 0.66 |
| 17-workspace-mobile-390x844.png | 93.48% | 99.27% | 0.97 |
| 18-preview-mobile-390x844.png | 96.02% | 99.50% | 0.67 |
| 19-preview-mobile-toggle-mobile-390x844.png | 96.01% | 99.50% | 0.67 |

Summary: average 97.04% exact, 99.54% tolerant; minimum 93.48% exact / 99.27% tolerant. No layout-shift deviations were detected by DOM assertions; the residual pixel differences are concentrated in antialiased text and Monaco rendering.

## 6. Deviations and known limitations

- The lowest exact match is state 17 (workspace at 390×844, 93.48% exact / 99.27% tolerant). The difference is in the Monaco/lower-pane text region; editor font, content, tab, and layout assertions pass.
- State 09 (desktop preview) has 96.18% exact / 99.54% tolerant, attributable to small text/antialiasing differences; preview structure, tabs, and mock-site classes match.
- In both the reference and migrated captures, states 18 and 19 are nearly identical (99.82% exact between them). At 390px the mock site is narrower than the original 420px mobile cap, so the device toggle changes the selected button state but not visible frame width. This is inherited WebX behavior, not a migration regression.
- The reference screenshots are viewport-only. The migrated app shows vertical document overflow in several states (`docs/webx-migration/layout-metrics.json`): preview with mobile frame selected at desktop width (1357px), mobile welcome (1259px), projects (1892px), workspace (1762px), and preview (2162px). Horizontal overflow is zero at every captured state. The WebX CSS is copied verbatim and uses scrollable page/preview containers, so this is recorded as inherited behavior rather than a new regression.
- The handoff’s documented cramped mobile workspace topbar remains: the reference capture used a DOM click for Preview at 390px, and the migrated verification did the same.
- AI, publishing, terminal/runtime, persistence, and live preview remain simulated exactly as in the WebX prototype. No backend functionality was fabricated.
- WebX’s shared `prompt` state (new-project description and chat composer) was preserved deliberately; it is original technical debt, not a migration change.
- This model could not visually interpret PNGs directly. Visual verification used quantitative pixel comparison plus DOM/geometry assertions; a human design sign-off is still recommended.
- The previous API-backed plan/workspace screens are disconnected from their URLs for now. Contracts, client, and screen modules are retained for later reconnection.

## 7. Tech debt and next steps

1. Decide whether to reconnect the Next.js plan/workspace screens to real API services or to fold WebX state-driven views into URL routing.
2. Address the shared `prompt` state and cramped mobile topbar in a separate, behavior-reviewed refinement.
3. After design sign-off, prune the inactive Tailwind/theme dependencies and `globals.legacy.css`, or document their intended reuse.
4. Add an automated browser test script so the 19-state comparison and 15 functional checks are repeatable in CI.
5. When backend contracts exist, connect the retained API client without changing the WebX visual baseline.
6. Obtain a human visual review of the captured screenshots; pixel metrics are evidence, not a substitute for design approval.

## 8. Safety / repository state

- WebX source was not modified.
- No commits, pushes, merges, branch switches, or resets were performed.
- Existing API contracts, utilities, reusable shadcn components, theme infrastructure, and unrelated project files were preserved.
- All migration artifacts and edits remain uncommitted on `feat/frontend-refinement`.
