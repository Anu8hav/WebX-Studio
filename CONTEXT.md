# Site Studio — Repository Context

Updated 2026-12-21 (frontend status refresh). This file orients a new contributor/agent to the workspace.

## What this repo is

Site Studio is a guided website/app builder product. The frontend is the platform UI where a user describes an app and inspects a workspace (preview/code). The repository also contains `backend/db/` and `backend/workspace-service/`; their existence does not imply that the active frontend is connected.

Current frontend phase: Next.js-hosted WebX prototype with local workspace editing and ZIP snapshot export. AI, authentication, publishing, terminal execution and runtime preview remain disconnected.

**Naming:** the official product name remains **Site Studio**. **WebX Studio** is the original frontend implementation authored by Sheen; its brand/copy are preserved inside the active UI as part of the visual baseline.

## Top-level layout

| Path | Purpose |
|---|---|
| `frontend/` | Next.js application (the runnable code in this repo). |
| `backend/` | Database and workspace-service work; not modified or integration-tested in this frontend pass. |
| `docs/WEBX_MIGRATION_REPORT.md` | Source/target commits, migration details, verification evidence, deviations, limitations, and next steps for the WebX migration. |
| `docs/webx-migration/` | Migrated screenshots plus browser-error, layout-metric, functional-check, and pixel-diff artifacts. |
| `docs/FRONTEND_STATUS.md` | Current frontend implementation/verification status and known limitations. |
| `docs/FRONTEND_FINAL_FIXES_REPORT.md` | Latest workspace enhancement implementation, verification and limitations. |
| `design-refernces/` | Design/reference material (note: folder name is spelled `refernces`). Contains final WebP renders, Stitch HTML exports, design system/spec docs, the execution brief, and the WebX handoff package. |
| `BIGPICKLE-01.md` | Root copy of the original frontend execution instruction. |
| `README.md` | Minimal repo title (`# Site Studio`). |

Current working branch: `feat/frontend-final-fixes` at `2d0ba08` (`feat(frontend): refine workspace UI and project download`). Migration baseline context remains: `feat/frontend-refinement` baseline `9563ce7`, tag `backup-before-webx-migration`; WebX source worktree `/Users/sheen/webx-source` is detached at `b3eb568` and read-only.

## Frontend (`frontend/`)

### Stack

- Next.js `16.5.3` (App Router, Turbopack) + React `19.3.1` + TypeScript.
- Active UI styling: WebX `index.css`/`App.css` copied into `src/components/webx/`; Tailwind preflight is **not** imported by the active `globals.css`.
- Active fonts: locally bundled Inter, Space Grotesk and JetBrains Mono, mapped via `src/components/webx/webx-fonts.css`. IBM Plex assets remain historical. `next/font/google` is intentionally avoided.
- UI/helpers retained: `@base-ui/react`, `class-variance-authority`, `clsx`/`cn`/`tailwind-merge`, `lucide-react`, `next-themes`, `sonner`, `cmdk`, `react-hook-form` + `zod`, `@tanstack/react-query`, `motion`, `recharts`. Tailwind and theme packages remain installed but are inactive in the active WebX UI.
- Editor: `@monaco-editor/react` + `monaco-editor`, loaded client-only with `ssr: false`.

Package scripts (`frontend/package.json`): `dev` (`next dev`), `build` (`next build`), `start` (`next start`), `lint` (`eslint`). No automated test script is defined.

### App routes (`frontend/src/app/`)

| Route | File | Active screen |
|---|---|---|
| `/` | `app/page.tsx` | WebX flow (`WebxApp`); starts on Welcome. |
| `/projects` | `app/projects/page.tsx` | WebX flow; legacy `ProjectsScreen` retained but disconnected. |
| `/projects/[projectId]/plan` | `app/projects/[projectId]/plan/page.tsx` | WebX flow; legacy `PlanScreen` retained but disconnected. |
| `/projects/[projectId]/workspace` | `app/projects/[projectId]/workspace/page.tsx` | WebX flow; legacy `WorkspaceScreen` retained but disconnected. |

All route files remain in place. The WebX flow uses internal `view` state and typed resource hashes rather than project URL navigation. `app/layout.tsx` sets Site Studio metadata and `theme-color`, loads local fonts/WebX CSS and initializes theme/font-size preferences before paint. The active UI does **not** use the legacy `ThemeProvider`. `app/globals.legacy.css` archives the previous Tailwind/token stylesheet.

### Key modules

- `src/components/webx/WebxApp.tsx` — active client shell; local projects/search, per-project editable snapshot files, hidden-by-default explorer, Monaco, static preview/device controls, sidebar drawer/collapse, accessibility controls and toasts.
- `src/components/webx/SiteHeader.tsx`, `site-header.css`, `siteNavigation.ts` — themed responsive header, skip link and typed hash navigation.
- `src/components/webx/webx-tokens.css` — enhanced light/dark tokens/reset and root font-scale variable.
- `src/components/webx/webx-app.css` — WebX layout/styles with bounded scrolling and preview container queries.
- `src/lib/download-project.ts` — client-side ZIP32 snapshot writer with UTF-8 filenames and path/artifact guards; unit checks in `download-project.test.mjs`.
- `src/components/webx/webx-fonts.css` — maps local font variables onto WebX token names.
- `src/assets/webx/` — WebX source assets copied for parity.
- `public/favicon.svg`, `public/icons.svg` — WebX static assets.
- `src/components/layout/site-header.tsx`, `src/components/project/*`, `src/components/workspace/*`, `src/components/theme-provider.tsx`, `src/components/ui/*` — previous Site Studio modules retained for later reuse; not used by the active WebX flow.
- `src/lib/api/contracts.ts` — Zod schemas/types for the API boundary (`ProjectSummary`, `CreateProjectInput`, `PlanPayload`, `ApiResult`, `AppMode`).
- `src/lib/api/client.ts` — typed fetch client/adapter. Reads `NEXT_PUBLIC_PLATFORM_API_BASE_URL`; when unset, exposes `apiStatus.connected === false` and returns honest "not configured / cannot reach" results instead of faking data. Implements `listProjects`, `createProject` (idempotency header), and a provisional `approvePlan` endpoint.
- `src/lib/utils.ts` — `cn` utility re-export.

### Design references

Active visual baseline: the checked-in WebX enhancement described by `docs/FRONTEND_ENHANCEMENTS_REPORT.md`, plus scoped workspace refinements in `docs/FRONTEND_FINAL_FIXES_REPORT.md`. The original `design-refernces/WEBX-FRONTEND-HANDOFF/` and its 19 captures document the earlier migration, not the newer homepage/theme design.

Historical/final approved renders (retained, not used as the active baseline): `design-refernces/final_renders/design-references/final-renders/04_home_light.webp`, `04_home_dark.webp`, `08_plan_approval_light.webp`, `08_plan_approval_dark.webp`, `10_live_preview_light.webp`, `10_live_preview_dark.webp`, `12_code_workspace_light.webp`, and `12_code_workspace_dark.webp`.

Stitch HTML exports and `site_studio_design_system.md` remain secondary references for tokens/content/dimensions only. Sample images inside Stitch exports are illustrative content, not signed-in user data or layout targets.

## Backend / integration status

- Backend directories exist, but this pass does not assess their implementation or readiness.
- `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is not configured by default (`frontend/.env.example` documents it). The active WebX UI is a state-driven prototype and does not call the API; the retained client exposes honest disconnected states for future integration.
- API contracts currently typed in code: `GET /projects` -> `ProjectSummary[]`, `POST /projects` (`prompt`, `mode`, `idempotencyKey`) -> `{ id }`, `POST /projects/{id}/plan/approve` (provisional) -> `{ revisionId }`. Chat, save-with-revision, build/export, revision history, generated files/diagnostics, and auth/account contracts are still pending.
- WebX AI, publishing, terminal/runtime, persistence and preview execution remain disconnected. Local editing and ZIP snapshot downloads work without backend calls; neither implies generated-code execution.

## Local development

Run from `frontend/`:

```powershell
npm install
npm run dev      # local dev server
npm run lint     # eslint
npx tsc --noEmit # type check
npm run build    # production build
npm run start    # production server after build
```

Optional env: copy `frontend/.env.example` to `frontend/.env.local` and set `NEXT_PUBLIC_PLATFORM_API_BASE_URL` when a workspace service exists.

## Verification / current limitations

See `docs/WEBX_MIGRATION_REPORT.md` and `docs/FRONTEND_STATUS.md` for full evidence.

- Starting HEAD `2d0ba08` had two React lint failures and ZIP buffer typing errors. The current uncommitted frontend pass fixes them; lint, TypeScript, production build, 12 contrast tests and 4 ZIP tests pass.
- Fresh production Chrome verification: 48 passed / 0 failed across desktop/tablet/mobile and both themes. New evidence is in `docs/frontend-final-fixes/`; the repeatable script is `docs/frontend-enhancements/workspace-check.mjs`.
- Limitations: backend-dependent flows remain disconnected/simulated; shared WebX `prompt` state preserved; preview/download are prototype exports (not real build/publish/runtime); no automated test script exists.

## Working conventions / cautions

- Preserve the Next.js host, existing route files, API contracts, utilities, reusable components, and unrelated work; do not reinitialize or make backend/commit/push changes unless asked.
- Preserve the checked-in WebX enhancement design, light/dark themes, Inter/Space Grotesk/JetBrains Mono fonts and attribution. Do not revert it to the migration-era IBM Plex design or introduce Tailwind preflight.
- Keep the UI honest: never fake real projects/builds/approvals/exports/auth state or connect simulated WebX services without a real backend.
- Product name is Site Studio; WebX Studio is the original Sheen-authored implementation and its in-UI brand should remain unless explicitly changed.
- `design-refernces/` is intentionally spelled as-is in this workspace; preserve existing paths unless a rename is explicitly requested.
- Prefer small, verifiable changes; run lint/typecheck/build and browser checks for frontend changes when feasible.
