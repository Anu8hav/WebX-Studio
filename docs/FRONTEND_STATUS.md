# Site Studio frontend status

Updated 2026-12-18. Scope: frontend UI only. No backend, commits, pushes, or merges.

## What is implemented

- `frontend/src/app/`: Home, Projects, Plan, and Workspace routes with the 56 px shared header.
- Warm ivory / forest-green semantic tokens, light/dark/system themes (`next-themes`), Inter + JetBrains Mono, responsive layouts.
- Home: prompt validation, working/visual mode, starter prompts, `sessionStorage` draft restore, typed create-project call, honest disconnected message.
- Projects: project list/search with disconnected state.
- Plan: sample plan review, page/feature toggles, inline edit, style choices, typed approval call, honest disconnected message.
- Workspace: shared Preview/Code shell, assistant panel, sample preview, file tabs/tree, mobile file picker, dirty-file state, Monaco editor, diagnostics footer with explicit "not run / unavailable" labels.
- `frontend/src/lib/api/`: typed API boundary and disconnected adapter. `frontend/.env.example` documents `NEXT_PUBLIC_PLATFORM_API_BASE_URL`.
- Installed missing referenced packages `@base-ui/react` and `class-variance-authority`; removed dead CSS imports.

## Verification evidence

Commands run in `frontend/` after the final code edits:

- `npx tsc --noEmit` — passed, exit 0.
- `npm run lint` — passed, no errors, exit 0.
- `npm run build` — passed, exit 0. Next.js 16.5.3 / Turbopack; 7 routes generated; dynamic `/projects/[projectId]/plan` and `/projects/[projectId]/workspace` use partial prerender.

Browser checks used Playwright MCP DOM/geometry/console assertions at 1440×1024 and 390×844, in both light and dark themes, across `/`, `/projects`, `/projects/demo/plan`, and `/projects/demo/workspace`. Screenshots were saved under `.playwright-mcp/` but were not visually interpreted.

- Header height `56` px at both viewports and themes; composer width `672` px desktop and `327` px mobile.
- Theme colors: light body `rgb(247, 246, 242)`, dark body `rgb(21, 26, 24)`; theme persisted across route navigation.
- No horizontal overflow on checked routes (`scrollWidth <= innerWidth`), including Code mode at 390 px.
- No console errors or warnings on the checked flows.
- Prompt and mode restored after reload from `sessionStorage`; account menu closes on Escape.
- Monaco loads in Code mode on desktop and mobile after the Turbopack worker URL fix; zero console errors.
- Mobile Code mode exposes the file picker; changing files updates the open path. Save/Export are disabled while the service is disconnected (Export also disables while files are dirty). No nested buttons remain.
- Home build and Plan approval stay on their routes and display the missing-service reason instead of fabricating success.

No test script exists in `package.json`; the checks above were browser assertions, not committed automated tests.

## Limitations

- The eight approved WebP reference renders could not be decoded by this model. Layout/token work used the written brief and Stitch HTML exports; pixel-level parity with those renders is **not verified**.
- `NEXT_PUBLIC_PLATFORM_API_BASE_URL` is unset. Project lists, create, approval, chat, save, export, build output, history, auth/account, and admin states are disconnected notices or fixtures, not real backend flows.
- Plan, preview, and source files are sample interface content. No build has run and no generated files or diagnostics exist.
- Monaco worker URLs are resolved relative to `code-editor.tsx` because Turbopack does not resolve bare package specifiers in `new URL()` here. Revisit on bundler/version changes.
- Frontend changes are uncommitted. `BIGPICKLE-01.md` and `design-refernces/` remain untracked.

## Pending backend contracts

- `GET /projects` → `ProjectSummary[]` (already Zod-validated in `frontend/src/lib/api/contracts.ts`).
- `POST /projects` with `prompt`, `mode`, `idempotencyKey` → `{ id }`.
- `POST /projects/{id}/plan/approve` → `{ revisionId }`; current path is provisional until the OpenAPI is agreed.
- Contracts still needed for chat changes, save with expected revision, build/export, revision history, generated files/diagnostics, and account/auth.
- Set `frontend/.env.local` from `.env.example` when the service is available.
