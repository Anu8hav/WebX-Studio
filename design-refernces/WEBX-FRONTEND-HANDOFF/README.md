# WebX Studio — Frontend Handoff

This folder is a self-contained handoff package for the **WebX Studio** frontend prototype. It is intended to let another engineer or AI coding agent understand, reproduce, and migrate this UI into an existing Next.js "Site Studio" application **without access to the original conversation history**.

## What this is

- A **frontend-only** Vite + React + TypeScript prototype (no backend, no real AI, no real publish/runtime).
- The UI is a single-page app with **state-driven view switching** (not URL routing).
- Most "product" actions are **simulated/stubbed** and are documented as such.

## Contents

| File | Purpose |
|---|---|
| [`CONTEXT.md`](./CONTEXT.md) | Exhaustive technical + functional project context (architecture, views, state, behaviors, gaps). |
| [`DESIGN_SYSTEM.md`](./DESIGN_SYSTEM.md) | Exact colors, typography, spacing/radius, borders, shadows, responsive breakpoints, interaction styles. |
| [`COMPONENT_MAP.md`](./COMPONENT_MAP.md) | UI sections, source locations, state dependencies, and recommended component boundaries for migration. |
| [`INTEGRATION.md`](./INTEGRATION.md) | Migration requirements for integrating into an existing Next.js Site Studio app while preserving visual fidelity. |
| [`DEPENDENCIES.md`](./DEPENDENCIES.md) | Dependencies, versions, purpose, and migration/compatibility notes. |
| [`screenshots/`](./screenshots/) | Actual browser screenshots of the running app (desktop + mobile + key states). |
| [`screenshots/_manifest.json`](./screenshots/_manifest.json) | Machine-readable screenshot manifest (file, viewport, view, state, interaction). |

## How the screenshots were captured

- App run locally with Vite dev server: `npm run dev -- --host 127.0.0.1 --port 4173` (served at `http://127.0.0.1:4173/`).
- Browser automation: Playwright (Chromium channel via local Google Chrome executable), headless.
- Primary desktop viewport: **1920x1080** (deviceScaleFactor 1).
- Mobile responsive viewport: **390x844** (deviceScaleFactor 3).
- Capture discipline: waited for `networkidle`, `document.fonts.ready`, and (for workspace views) `.monaco-editor` to render plus a short settle delay before each screenshot.
- No application source code was modified for this handoff.

## Screenshot index

| File | Viewport | View | State / interaction |
|---|---:|---|---|
| `01-welcome-desktop-1920x1080.png` | 1920x1080 | Welcome | Default landing; initial load. |
| `02-projects-desktop-1920x1080.png` | 1920x1080 | Projects | Default list (6 seeded projects); clicked "Open projects". |
| `03-projects-empty-search-desktop-1920x1080.png` | 1920x1080 | Projects | Empty search result; typed `zzzz-no-match`. |
| `04-new-project-desktop-1920x1080.png` | 1920x1080 | New project | Empty form; clicked "New project". |
| `05-new-project-filled-desktop-1920x1080.png` | 1920x1080 | New project | Form filled (name + description) before submit. |
| `06-workspace-newly-created-project-desktop-1920x1080.png` | 1920x1080 | Workspace | Newly created project "Harbor Coffee"; Terminal tab; brief saved in chat. |
| `07-workspace-terminal-output-desktop-1920x1080.png` | 1920x1080 | Workspace | Output terminal tab selected. |
| `08-workspace-terminal-problems-desktop-1920x1080.png` | 1920x1080 | Workspace | Problems terminal tab selected (0). |
| `09-preview-desktop-1920x1080.png` | 1920x1080 | Preview | Desktop preview mode; sample "Commonplace" site. |
| `10-preview-mobile-toggle-desktop-1920x1080.png` | 1920x1080 | Preview | Mobile device toggle selected inside desktop viewport. |
| `11-sidebar-collapsed-preview-desktop-1920x1080.png` | 1920x1080 | Preview | Sidebar collapsed; mobile toggle still selected. |
| `12-workspace-sidebar-collapsed-desktop-1920x1080.png` | 1920x1080 | Workspace | Sidebar collapsed; returned to Code view. |
| `13-workspace-existing-project-desktop-1920x1080.png` | 1920x1080 | Workspace | Existing seeded project "Acme Marketing Site" opened. |
| `14-welcome-mobile-390x844.png` | 390x844 | Welcome | Responsive mobile layout. |
| `15-projects-mobile-390x844.png` | 390x844 | Projects | Responsive mobile layout. |
| `16-new-project-mobile-390x844.png` | 390x844 | New project | Responsive mobile layout, empty form. |
| `17-workspace-mobile-390x844.png` | 390x844 | Workspace | Responsive mobile layout; newly created project open. |
| `18-preview-mobile-390x844.png` | 390x844 | Preview | Responsive mobile layout; default desktop preview mode. |
| `19-preview-mobile-toggle-mobile-390x844.png` | 390x844 | Preview | Responsive mobile layout; mobile device toggle selected. |

## Quick verification (source of truth)

- Package/stack: `package.json`
- App entry: `index.html`, `src/main.tsx`
- All UI/behavior: `src/App.tsx`
- Styles/tokens: `src/index.css`, `src/App.css`
- Static assets: `public/favicon.svg`, `public/icons.svg`, `src/assets/*`

## Important caveats

- **No persistence**: created projects and edits live in React state only; refresh resets everything.
- **No real AI / publish / terminal / file system**: "Assistant" and "Publish" are explicit stubs; terminal shows static placeholder messages.
- **Preview is a static mock**: the preview renders a hard-coded "Commonplace" marketing page, not the Monaco code / not the selected project.
- **`axios` is installed but unused** in source.
- The repo README is the default Vite template and does **not** describe this product.

See `CONTEXT.md` and `INTEGRATION.md` for migration-critical details.
