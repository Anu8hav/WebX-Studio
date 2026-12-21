# Site Studio frontend status

Updated 2026-12-21. Branch: `feat/frontend-final-fixes`; starting HEAD `2d0ba08`. The workspace enhancement changes described below are uncommitted. Existing documentation edits were preserved. No backend changes, branch changes, staging, commits, pushes or merges were performed.

## Implemented

- Incremental migration of WebX enhancement commit `c3614084c3e2dc3486be6504952e571725dd29b0` into the existing Next.js 16.5.3 App Router application.
- Redesigned responsive homepage, reusable sticky SiteHeader, WebX SVG branding, typed hash navigation, resource/settings views, light/dark tokens and local Inter / Space Grotesk / JetBrains Mono fonts.
- Saved/system theme is applied in the head before paint; hydration-safe theme subscription, persistent toggles, blocked-storage handling and browser theme-color updates.
- Accessible native project-card buttons, skip link, visible focus, mobile navigation with Escape/focus restoration, reduced-motion behavior and 12 source contrast tests against actual migrated tokens.
- Preserved local project creation/search, file panel, dynamically loaded client-only Monaco editing, terminal tabs, sidebar controls and static preview/device toggles.
- Fixed inherited mobile topbar overlap: Preview is now reachable by an ordinary click at 390×844.
- Completed local project ZIP export through the existing `frontend/src/lib/download-project.ts`: exact current editable files and nested paths, export notes and metadata. UTF-8 flags, safe path/artifact checks and buffer typing are verified by regression tests.
- Completed viewport-bound shell, independent sidebar/workspace scrolling, mobile drawer, focus containment, Escape/overlay/close behavior and desktop collapse.
- Files remains hidden by default. Explorer selection and per-file/per-project edits survive hiding, preview/code changes and reopening projects within the session. Available snapshot files replace inert placeholder rows; unavailable components are not invented.
- Preview frames have responsive container-based sample layouts, mobile/desktop widths and maximization. Labels explicitly identify a static sample, not generated-code execution.
- Completed existing 85–200% font-scale preference: pre-paint initialization, hydration-safe state, persistent keyboard-accessible controls, reset and focus restoration. Interface/Monaco text scales; sample website typography does not. Enlarged header navigation uses its existing disclosure to avoid overlap.
- Fixed both reproduced React effect-state lint errors and ZIP `BlobPart` TypeScript errors without suppression or unsafe casts.
- Added honest disconnected-auth UI: header now says `Sign Up`, Settings includes a disabled `Log out` action with the integration boundary documented in the UI. No fake session or logout flow was introduced.
- Added persistent High contrast and Wide spacing preferences using pre-paint data attributes and token overrides. The Accessibility panel now contains font controls, both preference toggles, and Reset to default; Escape, outside click, and toolbar toggle dismiss it.
- Browser metadata now uses `WebX Studio` and the compact `/webx-logo.svg` favicon.
- Focused Chrome work verified title/favicon behavior and exercised the new settings/auth/accessibility paths, but the ad-hoc 18-case matrix did not complete cleanly because of brittle mobile workspace navigation in the temporary harness; it is not counted as passing evidence.
- No application dependency, backend, database, AI orchestration, sandbox or API-contract changes. Font license terms/copyright notices included; original design attribution preserved.

## Current verification

See [FRONTEND_FINAL_FIXES_REPORT.md](FRONTEND_FINAL_FIXES_REPORT.md) for this implementation and fresh evidence. [FRONTEND_ENHANCEMENTS_REPORT.md](FRONTEND_ENHANCEMENTS_REPORT.md) remains the historical source-migration report.

| Check | Result |
|---|---|
| `npm run lint` | Passed. |
| `npx tsc --noEmit` | Passed. |
| `npm run build` | Passed, Next.js 16.5.3/Turbopack; all preserved routes generated. |
| Header contrast tests | 12 passed, 0 failed. |
| ZIP regression tests | 4 passed, 0 failed. |
| Production Chrome browser checks | 48 passed, 0 failed. |
| Console warnings/errors and uncaught/hydration errors | 0 in the six tested viewport/theme flows. |
| Horizontal document/main overflow | None in the recorded layouts, including 110/125/150/200% preview, 200% workspace/files/home and pre-hydration saved 200%. |
| Dependency install/audit | Not rerun; no dependency changes. Historical advisories below remain unassessed. |

Fresh browser coverage: 1920×1080 desktop, 390×844 mobile, 820×1180 tablet in light/dark; short-height sidebar scrolling, drawer keyboard/focus/close actions, hidden Files and folder controls, actual keyboard Monaco edits across files/projects, ZIP contents/CRC verification with Python's independent ZIP reader, preview widths/container reflow/maximization, font limits/reset/keyboard/persistence/storage failures/pre-hydration, visible focus and all four preserved URLs.

Fresh evidence: `docs/frontend-final-fixes/browser-results.json`, six accessibility snapshots and 18 screenshots. Repeat with `docs/frontend-enhancements/workspace-check.mjs` using an installed Playwright module and production server on port 3200. Historical `browser-check.mjs`, its results and earlier screenshots are unchanged; their source-comparison tests were not rerun or relabeled.

## Routes and integration boundaries

All existing route files and API integration code are unchanged:

- `/`
- `/projects`
- `/projects/[projectId]/plan`
- `/projects/[projectId]/workspace`

All four still render the state-driven WebX flow, as they did at the central baseline. Route parameters do not select an API-backed project; legacy plan/workspace screen modules remain retained but disconnected. A successful route smoke test is not proof of plan approval or backend integration.

Preserved client/contracts: `frontend/src/lib/api/client.ts` and `contracts.ts`, including `GET /projects`, `POST /projects` with idempotency key, and provisional `POST /projects/{id}/plan/approve`. Set `NEXT_PUBLIC_PLATFORM_API_BASE_URL` only when a real service is available; deliberate UI reconnection is still required.

## Remaining limitations

- Projects/edits are in memory; refresh loses them. Preview is a static sample and does not execute editor content.
- ZIP download exports available in-memory source, including `app/(marketing)/page.tsx`. Missing imported sample components are explicitly documented; this is not a complete runnable app. File-path filtering is not a content secret scanner; do not paste credentials into exported source.
- AI, authentication, publishing, terminal execution, persistence and real runtime remain disconnected. No fake authenticated state or backend success was introduced.
- Local project names are still prototype identity; shared prompt state remains inherited debt. Real API IDs/contracts are preserved separately.
- Historical `npm audit` reported two package findings (high DOMPurify, moderate Monaco through DOMPurify). Audit was not rerun here; review before release. No forced downgrade applied.
- Browser coverage is Chrome-only, not a complete assistive-technology or Lighthouse/axe audit. Source contrast tests cover header pairs only.
- `next-dev-loop` could not pass preflight because `agent-browser` is unavailable; no global tool was installed. Production browser checks used installed Playwright instead.
- Future strict CSP must authorize the fixed inline theme bootstrap. Live OS-theme changes and cross-tab preference synchronization are not implemented.
- Human design/accessibility sign-off and backend-connected testing remain pending.

## Historical evidence and Git

`docs/WEBX_MIGRATION_REPORT.md` and `docs/webx-migration/` are unchanged historical evidence for the earlier migration. Their old branch/status and pixel metrics do not describe this enhancement pass.

Current branch remains `feat/frontend-final-fixes` at `2d0ba08`. Implementation, tests, fresh evidence and documentation changes are uncommitted. No branch switch, stash, reset, cherry-pick, merge, commit, push, deployment or PR creation was performed in this implementation pass.
