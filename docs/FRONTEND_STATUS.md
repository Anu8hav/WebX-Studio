# Site Studio frontend status

Updated 2026-12-20. Branch: `feat/frontend-enhancements`; central baseline `1c1d34b`. Frontend-only, uncommitted work awaiting human review.

## Implemented

- Incremental migration of WebX enhancement commit `c3614084c3e2dc3486be6504952e571725dd29b0` into the existing Next.js 16.5.3 App Router application.
- Redesigned responsive homepage, reusable sticky SiteHeader, WebX SVG branding, typed hash navigation, resource/settings views, light/dark tokens and local Inter / Space Grotesk / JetBrains Mono fonts.
- Saved/system theme is applied in the head before paint; hydration-safe theme subscription, persistent toggles, blocked-storage handling and browser theme-color updates.
- Accessible native project-card buttons, skip link, visible focus, mobile navigation with Escape/focus restoration, reduced-motion behavior and 12 source contrast tests against actual migrated tokens.
- Preserved local project creation/search, file panel, dynamically loaded client-only Monaco editing, terminal tabs, sidebar controls and static preview/device toggles.
- Fixed inherited mobile topbar overlap: Preview is now reachable by an ordinary click at 390×844.
- No application dependency, backend, database, AI orchestration, sandbox or API-contract changes. Font license terms/copyright notices included; original design attribution preserved.

## Current verification

See [FRONTEND_ENHANCEMENTS_REPORT.md](FRONTEND_ENHANCEMENTS_REPORT.md) for source mapping, architecture, skills, security findings, commands and limitations.

| Check | Result |
|---|---|
| `npm ci` | Passed; existing peer warnings and audit findings noted below. |
| `npm run lint` | Passed, no errors/warnings. |
| `npx tsc --noEmit` | Passed. |
| `npm run build` | Passed, Next.js 16.5.3/Turbopack. |
| Header contrast tests | 12 passed, 0 failed. |
| Production Chrome browser checks | 36 passed, 0 failed. |
| Console warnings/errors and uncaught/hydration errors | 0 in the tested scenarios. |
| Horizontal document overflow | None in 30 recorded source/target measurements. |

Browser coverage: 1920×1080 desktop, 390×844 mobile, 820×1180 tablet; light/dark themes; initial/system/saved themes, persistence, blocked storage, pre-hydration surface, keyboard skip/focus, all header links, mobile menu, disconnected auth notice, local project creation/search/reopening, Monaco keyboard edits and retention, terminal tabs, sidebar collapse, preview/code/device controls and all four baseline URLs.

Evidence: `docs/frontend-enhancements/browser-results.json`, six accessibility snapshots, repeatable `browser-check.mjs`, and 26 new screenshots in `docs/frontend-enhancements/screenshots/`. Updated Vite source captures are included beside Next.js captures. Title geometry matches across six home comparisons; no visual-similarity percentage is claimed.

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
- AI, authentication, publishing, terminal execution, persistence and real runtime remain disconnected. No fake authenticated state or backend success was introduced.
- Local project names are still prototype identity; shared prompt state remains inherited debt. Real API IDs/contracts are preserved separately.
- `npm audit`: two existing package findings (high DOMPurify, moderate Monaco through DOMPurify). Review before release; no forced downgrade applied.
- Browser coverage is Chrome-only, not a complete assistive-technology or Lighthouse/axe audit. Source contrast tests cover header pairs only.
- `next-dev-loop` could not pass preflight because `agent-browser` is unavailable; no global tool was installed. Production browser checks used installed Playwright instead.
- Future strict CSP must authorize the fixed inline theme bootstrap. Live OS-theme changes and cross-tab preference synchronization are not implemented.
- Human design/accessibility sign-off and backend-connected testing remain pending.

## Historical evidence and Git

`docs/WEBX_MIGRATION_REPORT.md` and `docs/webx-migration/` are unchanged historical evidence for the earlier migration. Their old branch/status and pixel metrics do not describe this enhancement pass.

All current enhancement work remains unstaged and uncommitted on `feat/frontend-enhancements`. No branch switch, cherry-pick, merge, commit, push or PR creation was performed.
