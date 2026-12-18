# Site Studio — Repository Context

This file is a grounded snapshot of the `C:\Site-Studio` workspace as inspected on 2026-12-18. It describes the whole folder so a new contributor/agent can orient quickly.

## What this repo is

Site Studio is a guided website/app builder product. The frontend is the platform UI where a user describes an app, reviews an editable plan, and inspects a generated workspace (preview/code). The full product (per the design/capstone context in `design-refernces/`) also includes workspace/agent/build services, but **this repository currently contains only the frontend UI plus reference docs/assets**.

Current phase: frontend-first UI implementation. No backend services are implemented in this repo.

## Top-level layout

| Path | Purpose |
|---|---|
| `frontend/` | Next.js application (the runnable code in this repo). |
| `docs/FRONTEND_STATUS.md` | Latest frontend implementation/verification status and known limitations. |
| `design-refernces/` | Design/reference material (note: folder name is spelled `refernces`). Contains final WebP renders, Stitch HTML exports, design system/spec docs, and the execution brief (`BIGPICKLE-01.md`, `SITE-STUDIO-FRONTEND-CONTEXT.md`). |
| `BIGPICKLE-01.md` | Root copy of the frontend execution instruction used for the build pass. |
| `README.md` | Minimal repo title (`# Site Studio`). |
| `.git/`, `.playwright-mcp/` | Git metadata and local Playwright MCP artifacts/screenshots from verification runs. |

Git state at inspection: branch `feat/frontend` tracking `origin/feat/frontend`; untracked items included `BIGPICKLE-01.md`, `design-refernces/`, and `docs/`.

## Frontend (`frontend/`)

### Stack

- Next.js `16.5.3` (App Router, Turbopack) + React `19.3.1` + TypeScript.
- Tailwind CSS `4.3.3` (via `@tailwindcss/turbopack` / `@import "tailwindcss"`).
- UI/helpers: `@base-ui/react`, `class-variance-authority`, `clsx`/`cn`/`tailwind-merge`, `lucide-react`, `next-themes`, `sonner`, `cmdk`, `react-hook-form` + `zod`, `@tanstack/react-query` (installed), `motion`, `recharts`.
- Editor: `@monaco-editor/react` + `monaco-editor`.
- Fonts: Inter (`--font-inter`) and JetBrains Mono (`--font-jetbrains`) loaded in `src/app/layout.tsx`.

Package scripts (`frontend/package.json`): `dev` (`next dev`), `build` (`next build`), `start` (`next start`), `lint` (`eslint`). No test script is defined.

### App routes (`frontend/src/app/`)

| Route | File | Screen |
|---|---|---|
| `/` | `app/page.tsx` | Home / prompt composer (`HomeScreen`). |
| `/projects` | `app/projects/page.tsx` | Project list/search (`ProjectsScreen`). |
| `/projects/[projectId]/plan` | `app/projects/[projectId]/plan/page.tsx` | Plan review/approval (`PlanScreen`). |
| `/projects/[projectId]/workspace` | `app/projects/[projectId]/workspace/page.tsx` | Preview/Code workspace (`WorkspaceScreen`). |

`app/layout.tsx` sets metadata ("Site Studio"), loads fonts, applies `ThemeProvider`, and wraps the body. `app/globals.css` defines the semantic design tokens (light/dark), base styles, and shared utility classes (`.btn-primary`, `.btn-secondary`, `.btn-icon`, `.panel`, `.segmented`, `.status-chip`/notice patterns used by screens).

### Key modules

- `src/components/layout/site-header.tsx` — shared 56px header (logo/home link, My projects link, account/appearance menu with Light/Dark/System theme selection; Escape closes menu). Exports `LogoMark`.
- `src/components/project/home-screen.tsx` — prompt composer (max-w 672px), Working app / Visual mock-up mode, starter prompts, validation (min 10 chars), duplicate-submit prevention, draft persistence in `sessionStorage` (`site-studio:draft:v1`), typed create-project call, recent-projects area with honest disconnected/loading/empty states.
- `src/components/project/projects-screen.tsx` — projects list/search with disconnected/loading/empty states.
- `src/components/project/plan-screen.tsx` — sample plan review (pages/features toggles, inline edit, style choice, technical-contract details), approval action; displays honest disconnected/sample-plan messaging.
- `src/components/workspace/workspace-screen.tsx` — shared Preview/Code workspace shell: chat panel, Preview/Code mode, device sizing, sample preview, file tree/tabs, mobile pane switching, dirty-file state, diagnostics area with explicit "not run / unavailable" labels. Uses fixture/sample content (no real build output).
- `src/components/workspace/code-editor.tsx` — Monaco editor wrapper (Turbopack worker URL handling noted in status).
- `src/components/theme-provider.tsx` — `next-themes` provider.
- `src/components/ui/` — shared UI primitives (button, input, dialog, dropdown, tabs, sheet, tooltip, etc.).
- `src/lib/api/contracts.ts` — Zod schemas/types for the API boundary (`ProjectSummary`, `CreateProjectInput`, `PlanPayload`, `ApiResult`, `AppMode`).
- `src/lib/api/client.ts` — typed fetch client/adapter. Reads `NEXT_PUBLIC_PLATFORM_API_BASE_URL`; when unset, exposes `apiStatus.connected === false` and returns honest "not configured / cannot reach" results instead of faking data. Implements `listProjects`, `createProject` (idempotency header), and a provisional `approvePlan` endpoint.
- `src/lib/utils.ts` — `cn` utility re-export.

### Design references

Final approved UI renders (visual source of truth for layout/spacing/color/controls):
- `design-refernces/final_renders/design-references/final-renders/04_home_light.webp`
- `design-refernces/final_renders/design-references/final-renders/04_home_dark.webp`
- `design-refernces/final_renders/design-references/final-renders/08_plan_approval_light.webp`
- `design-refernces/final_renders/design-references/final-renders/08_plan_approval_dark.webp`
- `design-refernces/final_renders/design-references/final-renders/10_live_preview_light.webp`
- `design-refernces/final_renders/design-references/final-renders/10_live_preview_dark.webp`
- `design-refernces/final_renders/design-references/final-renders/12_code_workspace_light.webp`
- `design-refernces/final_renders/design-references/final-renders/12_code_workspace_dark.webp`

Secondary implementation references (tokens/content/dimensions only, not to copy literally): matching `code.html` pages under `design-refernces/stitch/stitch_task_management_system/` and `site_studio_design_system.md`. Sample images inside Stitch exports are illustrative content (avatar/coffee/coast), not signed-in user data or layout targets.

## Backend / integration status

- No backend code in this repo.
- `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is not configured by default (`frontend/.env.example` documents it). With no service configured, the UI shows explicit disconnected/unavailable states and does not fabricate accounts, projects, builds, approvals, or exports.
- API contracts currently typed in code: `GET /projects` -> `ProjectSummary[]`, `POST /projects` (`prompt`, `mode`, `idempotencyKey`) -> `{ id }`, `POST /projects/{id}/plan/approve` (provisional) -> `{ revisionId }`. Chat, save-with-revision, build/export, revision history, generated files/diagnostics, and auth/account contracts are still pending.

## Local development

Run from `frontend/`:

```powershell
npm install
npm run dev      # local dev server
npm run lint     # eslint
npx tsc --noEmit # type check
npm run build    # production build
```

Optional env: copy `frontend/.env.example` to `frontend/.env.local` and set `NEXT_PUBLIC_PLATFORM_API_BASE_URL` when a workspace service exists.

## Verification / current limitations (from `docs/FRONTEND_STATUS.md`)

- Passed after the last recorded pass: `npx tsc --noEmit`, `npm run lint`, `npm run build` (exit 0).
- Playwright MCP DOM/geometry/console assertions were run at 1440x1024 and 390x844 in light/dark across core routes; no console errors/warnings reported on checked flows. Screenshots were not visually interpreted by the model.
- Limitations: final WebP renders were not pixel-verified by the model; backend-dependent flows are disconnected fixtures/notices; plan/preview/source files are sample interface content; Monaco worker URL resolution is a Turbopack-specific workaround; no automated test script exists.

## Working conventions / cautions

- Preserve existing scaffold and unrelated work; do not reinitialize or make backend/commit/push changes unless asked.
- Keep the UI honest: never fake real projects/builds/approvals/exports/auth state.
- Treat design renders as visual authority; use Stitch HTML/design spec as secondary reference; keep behavior/accessibility/security from the product brief.
- Use one component tree with semantic theme tokens (light/dark/system). Keep generated-app preview isolated from host theme.
- `design-refernces/` is intentionally spelled as-is in this workspace; preserve existing paths unless a rename is explicitly requested.
- Prefer small, verifiable changes; run lint/typecheck/build for frontend code changes when feasible.
