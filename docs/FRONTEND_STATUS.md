# Site Studio frontend status

Updated 2026-12-19 after the WebX migration. Scope: frontend UI only. No backend, commits, pushes, or merges. Full migration details are in `docs/WEBX_MIGRATION_REPORT.md`.

## What is implemented

- Active UI: the WebX Studio prototype ported into Next.js as `frontend/src/components/webx/WebxApp.tsx` (client component), rendered at `/`, `/projects`, and both legacy dynamic routes.
- WebX visual baseline: original `index.css`/`App.css` preserved in `src/components/webx/`; Tailwind preflight disabled in active `globals.css`; local IBM Plex Sans/Mono mapped onto WebX tokens.
- WebX behavior preserved: Welcome, Projects with search/empty state, New project form, state-driven workspace with file tree + Monaco + terminal tabs + assistant panel, Preview with desktop/mobile device toggle, collapsible sidebar, and toasts.
- Simulated services remain honest: AI not connected, publishing disabled, terminal/output/problems placeholders, in-memory projects/edits, static sample preview.
- Official product name remains Site Studio in metadata; WebX Studio is preserved as the original Sheen-authored brand inside the UI.
- Next.js route files, API contracts, typed client, utilities, theme infrastructure, reusable shadcn components, and legacy screen modules are retained. The legacy screens are disconnected from active routes during the migration window.

## Verification evidence

Commands run in `frontend/` after the final code edits:

- `npm run lint` — passed, no errors/warnings.
- `npx tsc --noEmit` — passed, exit 0.
- `npm run build` — passed. Next.js 16.5.3 / Turbopack; 7 routes generated; plan/workspace use partial prerender.
- Dev runtime: `npm run dev -- --hostname 127.0.0.1 --port 3000`; HTTP 200 on `/`.
- Production smoke: `next start -- --hostname 127.0.0.1 --port 3100`; HTTP 200 on `/` and `/projects/demo/plan`; brand rendered as `WebX Studio`; IBM Plex fonts loaded; Monaco mounted; zero console errors.

Browser verification used Chrome via Playwright 1.66.1 at 1920×1080 (DPR 1) and 390×844 (DPR 3). `document.fonts.ready` was awaited before capture, and `.monaco-editor` was awaited on workspace states.

- 19/19 manifest states captured to `docs/webx-migration/screenshots/` at the exact reference dimensions.
- Pixel comparison (`docs/webx-migration/visual-diff.json`): average 97.04% exact and 99.54% tolerant; minimum 93.48% exact / 99.27% tolerant. Tolerant means max per-channel delta ≤ 12/255.
- Functional checks (`docs/webx-migration/functional-checks.json`): 15 passed, 0 failed. Covered branding/metadata, local fonts, project search/empty state, validation, project creation, Monaco font, file selection, terminal tabs, assistant toast, preview/code and device toggles, sidebar collapse/expand, seeded project open, legacy route availability, mobile horizontal overflow, and mobile device toggle.
- Console/page errors: `[]` in `docs/webx-migration/browser-errors.json`; console warnings during functional checks: 0.
- No horizontal overflow was observed at any captured state (`document.documentElement.scrollWidth === window.innerWidth`).

## Deviations and limitations

- Residual pixel differences are concentrated in font/Monaco antialiasing. The lowest exact match is state 17 (workspace at 390×844, 93.48% exact / 99.27% tolerant); DOM, layout, font, and Monaco assertions pass.
- Reference and migrated captures both show states 18 and 19 nearly identical (99.82% exact difference between them): at 390px the mock site is narrower than the original 420px mobile cap, so the device toggle changes button state but not visible frame width.
- Vertical document overflow remains in several states (`docs/webx-migration/layout-metrics.json`), inherited from the verbatim WebX CSS and its scrollable page/preview containers. Reference captures were viewport-only. No horizontal overflow was found.
- The handoff’s cramped mobile workspace topbar remains; the reference and migrated Preview captures at 390px used a DOM click.
- AI, publishing, terminal/runtime, persistence, and live preview are simulated; no backend functionality was fabricated.
- WebX’s shared `prompt` state between the new-project description and chat composers was preserved intentionally as original behavior/tech debt.
- Screenshots were compared quantitatively; the model did not visually interpret the PNGs. Human design sign-off is still recommended.
- Legacy plan/workspace screens are disconnected from their URLs for now; contracts, client, and screen modules remain for later reconnection.

## Pending backend contracts

- `GET /projects` → `ProjectSummary[]` (already Zod-validated in `frontend/src/lib/api/contracts.ts`).
- `POST /projects` with `prompt`, `mode`, `idempotencyKey` → `{ id }`.
- `POST /projects/{id}/plan/approve` → `{ revisionId }`; current path is provisional until the OpenAPI is agreed.
- Contracts still needed for chat changes, save with expected revision, build/export, revision history, generated files/diagnostics, and account/auth.
- Set `frontend/.env.local` from `.env.example` when the service is available.

## Next steps

1. Decide whether to reconnect the retained API-backed plan/workspace screens or fold WebX state views into URL routing.
2. Address the shared `prompt` state and cramped mobile topbar in a separate behavior-reviewed refinement.
3. Prune or document inactive Tailwind/theme dependencies and `globals.legacy.css` after design sign-off.
4. Add an automated browser test script so the 19-state comparison and 15 functional checks are repeatable.
5. Obtain human visual review of the captured screenshots; pixel metrics are evidence, not design approval.

## Repository state

All migration edits and artifacts are uncommitted on `feat/frontend-refinement`. `/Users/sheen/webx-source` was not modified.
