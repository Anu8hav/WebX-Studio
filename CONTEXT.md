# Site Studio — Repository Context

Updated 2026-12-19 after the WebX frontend migration. This file orients a new contributor/agent to the workspace.

## What this repo is

Site Studio is a guided website/app builder product. The frontend is the platform UI where a user describes an app, reviews an editable plan, and inspects a generated workspace (preview/code). The full product (per the design/capstone context in `design-refernces/`) also includes workspace/agent/build services, but **this repository currently contains only the frontend UI plus reference docs/assets**.

Current phase: frontend-first UI implementation on a Next.js host with the WebX Studio prototype as the active visual baseline. No backend services are implemented in this repo.

**Naming:** the official product name remains **Site Studio**. **WebX Studio** is the original frontend implementation authored by Sheen; its brand/copy are preserved inside the active UI as part of the visual baseline.

## Top-level layout

| Path | Purpose |
|---|---|
| `frontend/` | Next.js application (the runnable code in this repo). |
| `docs/WEBX_MIGRATION_REPORT.md` | Source/target commits, migration details, verification evidence, deviations, limitations, and next steps for the WebX migration. |
| `docs/webx-migration/` | Migrated screenshots plus browser-error, layout-metric, functional-check, and pixel-diff artifacts. |
| `docs/FRONTEND_STATUS.md` | Current frontend implementation/verification status and known limitations. |
| `design-refernces/` | Design/reference material (note: folder name is spelled `refernces`). Contains final WebP renders, Stitch HTML exports, design system/spec docs, the execution brief, and the WebX handoff package. |
| `BIGPICKLE-01.md` | Root copy of the original frontend execution instruction. |
| `README.md` | Minimal repo title (`# Site Studio`). |

Working branch at the migration pass: `feat/frontend-refinement`, baseline `9563ce7`, tag `backup-before-webx-migration`. The WebX source worktree `/Users/sheen/webx-source` is detached at `b3eb568` and must be treated as read-only. Migration changes are uncommitted for manual review.

## Frontend (`frontend/`)

### Stack

- Next.js `16.5.3` (App Router, Turbopack) + React `19.3.1` + TypeScript.
- Active UI styling: WebX `index.css`/`App.css` copied into `src/components/webx/`; Tailwind preflight is **not** imported by the active `globals.css`.
- Active fonts: locally bundled IBM Plex Sans (400/500/600) and IBM Plex Mono (400/500) in `public/fonts/`, mapped onto WebX `--font`/`--mono` tokens via `src/components/webx/webx-fonts.css`. `next/font/google` is intentionally avoided.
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

All route files remain in place. The WebX flow uses internal `view` state rather than URL navigation. `app/layout.tsx` sets Site Studio metadata and `theme-color`, loads the local IBM Plex fonts and WebX CSS globally, and does **not** wrap the active UI in `ThemeProvider`. `app/globals.legacy.css` archives the previous Tailwind/token stylesheet for future reuse.

### Key modules

- `src/components/webx/WebxApp.tsx` — active client component ported from WebX `src/App.tsx`; preserves view state, projects data, search, project creation, file tree, Monaco workspace, terminal tabs, assistant panel, preview, device toggle, sidebar collapse, and toasts.
- `src/components/webx/webx-tokens.css` — original WebX global tokens/reset/base styles from `src/index.css`.
- `src/components/webx/webx-app.css` — original WebX component/layout styles from `src/App.css`.
- `src/components/webx/webx-fonts.css` — maps local font variables onto WebX token names.
- `src/assets/webx/` — WebX source assets copied for parity.
- `public/favicon.svg`, `public/icons.svg` — WebX static assets.
- `src/components/layout/site-header.tsx`, `src/components/project/*`, `src/components/workspace/*`, `src/components/theme-provider.tsx`, `src/components/ui/*` — previous Site Studio modules retained for later reuse; not used by the active WebX flow.
- `src/lib/api/contracts.ts` — Zod schemas/types for the API boundary (`ProjectSummary`, `CreateProjectInput`, `PlanPayload`, `ApiResult`, `AppMode`).
- `src/lib/api/client.ts` — typed fetch client/adapter. Reads `NEXT_PUBLIC_PLATFORM_API_BASE_URL`; when unset, exposes `apiStatus.connected === false` and returns honest "not configured / cannot reach" results instead of faking data. Implements `listProjects`, `createProject` (idempotency header), and a provisional `approvePlan` endpoint.
- `src/lib/utils.ts` — `cn` utility re-export.

### Design references

Active visual source of truth: `design-refernces/WEBX-FRONTEND-HANDOFF/` (README, CONTEXT, DESIGN_SYSTEM, COMPONENT_MAP, INTEGRATION, DEPENDENCIES, and `screenshots/_manifest.json` with 19 reference captures). WebX source/handoff supersede the older Stitch mockups for the active UI.

Historical/final approved renders (retained, not used as the active baseline): `design-refernces/final_renders/design-references/final-renders/04_home_light.webp`, `04_home_dark.webp`, `08_plan_approval_light.webp`, `08_plan_approval_dark.webp`, `10_live_preview_light.webp`, `10_live_preview_dark.webp`, `12_code_workspace_light.webp`, and `12_code_workspace_dark.webp`.

Stitch HTML exports and `site_studio_design_system.md` remain secondary references for tokens/content/dimensions only. Sample images inside Stitch exports are illustrative content, not signed-in user data or layout targets.

## Backend / integration status

- No backend code in this repo.
- `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is not configured by default (`frontend/.env.example` documents it). The active WebX UI is a state-driven prototype and does not call the API; the retained client exposes honest disconnected states for future integration.
- API contracts currently typed in code: `GET /projects` -> `ProjectSummary[]`, `POST /projects` (`prompt`, `mode`, `idempotencyKey`) -> `{ id }`, `POST /projects/{id}/plan/approve` (provisional) -> `{ revisionId }`. Chat, save-with-revision, build/export, revision history, generated files/diagnostics, and auth/account contracts are still pending.
- WebX AI, publishing, terminal/runtime, persistence, and preview execution are simulated and must remain honest placeholders.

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

- `npm run lint`, `npx tsc --noEmit`, and `npm run build` passed after the migration.
- 19 WebX states were captured at 1920×1080 (DPR 1) and 390×844 (DPR 3), awaited on `document.fonts.ready` and Monaco readiness, and compared against the handoff screenshots: average 97.04% exact / 99.54% tolerant pixel match.
- 15/15 browser functional checks passed; console errors and warnings were 0.
- Production `next start` smoke test passed on `/` and `/projects/demo/plan`.
- Limitations: backend-dependent flows remain disconnected/simulated; shared WebX `prompt` state preserved; mobile workspace topbar is cramped as documented in the handoff; screenshots were compared quantitatively, not visually interpreted by the model; no automated test script exists.

## Working conventions / cautions

- Preserve the Next.js host, existing route files, API contracts, utilities, reusable components, and unrelated work; do not reinitialize or make backend/commit/push changes unless asked.
- WebX handoff is the active visual authority; preserve its CSS tokens, IBM Plex typography, parchment/navy palette, spacing, borders, and responsive behavior. Do not introduce dark mode or Tailwind preflight into the active WebX UI.
- Keep the UI honest: never fake real projects/builds/approvals/exports/auth state or connect simulated WebX services without a real backend.
- Product name is Site Studio; WebX Studio is the original Sheen-authored implementation and its in-UI brand should remain unless explicitly changed.
- `design-refernces/` is intentionally spelled as-is in this workspace; preserve existing paths unless a rename is explicitly requested.
- Prefer small, verifiable changes; run lint/typecheck/build and browser checks for frontend changes when feasible.
