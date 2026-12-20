# Frontend enhancements migration

Date: 2026-12-20
Contributor: Sheenmj
Branch: `feat/frontend-enhancements`
Central repository: `Anu8hav/Site-Studio`, baseline `1c1d34b`
Source: `Sheenmj/Webx-Studio`, remote `webx`, branch `webx/feat/frontend-enhancements`
Source baseline: `b3eb568`
Enhancement commit: `c3614084c3e2dc3486be6504952e571725dd29b0`

## Scope and provenance

Incremental enhancement of the existing Next.js feature module, not a replacement application. The source diff contains 11 files, 1,263 insertions and 342 deletions. All changed source files and `HEADER.md` were inspected. Both SVG asset blobs match the source commit exactly. Existing uncommitted migration work was present at session start; it was preserved, inspected and completed rather than discarded.

The official metadata title remains **Site Studio**. The original **WebX Studio** branding and Sheen-authored source design remain inside the UI. The previous [migration report](WEBX_MIGRATION_REPORT.md) and its evidence are unchanged historical records.

## Migrated changes and file mapping

| Source | Destination / handling |
|---|---|
| `HEADER.md` | Header dimensions, theme behavior, component contract and attribution documented here; no Vite setup instructions copied into the Next.js app. |
| `index.html` | `frontend/src/app/layout.tsx`: metadata/viewport, synchronous head theme bootstrap, local fonts; HTML shell not copied. |
| `public/webx-logo.svg` | `frontend/public/webx-logo.svg`, unchanged asset. |
| `public/webx-studio.svg` | `frontend/public/webx-studio.svg`, unchanged header logo. |
| `src/App.css` | `frontend/src/components/webx/webx-app.css`; source styling plus mobile topbar sizing correction. |
| `src/App.tsx` | `frontend/src/components/webx/WebxApp.tsx`; redesigned homepage, settings/resources, native project-card buttons, themed editor, existing prototype workflows retained. |
| `src/SiteHeader.css` | `frontend/src/components/webx/site-header.css`, source responsive styling. |
| `src/SiteHeader.tsx` | `frontend/src/components/webx/SiteHeader.tsx`; explicit client boundary and `next/image` for the unoptimized local SVG. |
| `src/header-contrast.test.mjs` | `frontend/src/components/webx/header-contrast.test.mjs`; reads the actual migrated `webx-tokens.css`. |
| `src/index.css` | `frontend/src/components/webx/webx-tokens.css`; light/dark tokens and reset, with Vite `#root` selector removed. |
| `src/siteNavigation.ts` | `frontend/src/components/webx/siteNavigation.ts`; typed shared hash-navigation configuration. |
| Google font links | `frontend/public/fonts/{Inter,SpaceGrotesk,JetBrainsMono}-*.woff2`, layout `next/font/local` definitions and `webx-fonts.css` role mapping. |

Additional deliverables: this report, updated `FRONTEND_STATUS.md`, font license notice, and reproducible browser checks/screenshots under `docs/frontend-enhancements/`.

## Architecture and behavior

- Retains App Router, React, the feature-module boundary, existing global CSS import order, and inactive legacy modules. No second framework or new application dependency.
- Header: 68px sticky opaque surface, 1600px container, desktop navigation rail, tablet spacing, mobile disclosure below 768px, keyboard focus rings and skip link. Mobile menu focuses its first link; Escape returns focus to the menu toggle. It closes on navigation, outside pointer interaction, blur outside the header, and desktop resize.
- Header accepts typed navigation items, active page, home/logo overrides, theme callback, disconnected auth callback and an optional authenticated-action slot. That slot does not implement authentication.
- Homepage retains the source's 12-column layout, Folio Print Studio illustration, cream/violet/yellow/mint/sky palette and pink finite marquee. Reduced motion disables animations and scroll reveals.
- Fonts: Inter 400/500/600, Space Grotesk 500/600/700, JetBrains Mono 400/500 are self-hosted with `next/font/local`. SIL OFL 1.1 redistribution was verified against each family's Google Fonts `OFL.txt`; full terms and all three copyright notices are in `frontend/public/fonts/OFL.txt`. Old IBM Plex assets are not removed.
- Design credit preserved in `webx-app.css`: Unslop by Damir Sokolovsky (@heydamir), CC BY 4.0; source attribution: https://x.com/heydamir. This is a migration of that design pass, not a newly commissioned redesign.
- Theme bootstrap is a fixed, non-user-interpolated inline script in `<head>`, following installed Next.js documentation. It accepts only `light`/`dark` from `site-studio-theme`, otherwise uses system preference, and tolerates blocked storage. Only `<html>` suppresses the intentional attribute hydration warning. React subscribes to the resolved DOM theme with `useSyncExternalStore`; it does not overwrite a saved dark preference with an SSR light default. Toggles persist the explicit choice and update browser theme-color.
- Monaco remains dynamically imported inside a Client Component with `ssr: false` and a loading status. It renders only when a workspace opens; light/dark editor themes and local monospaced typography follow the active theme.
- Corrected mobile topbar flex sizing so wrapped actions occupy their real height rather than overlapping the file panel. This is an intentional functional improvement over the updated Vite source.
- Skip-link hashes do not reset the active workspace. Resource navigation remains hash/state based, matching the source. This migration does not turn the prototype into URL-backed project CRUD.

### Preserved central boundaries

`frontend/src/app/page.tsx`, `/projects` and the two `[projectId]` route files remain unchanged. API client/contracts, project identifiers at the API boundary, plan approval client and legacy screen components remain unchanged.

**Important baseline limitation:** at `1c1d34b`, all four URLs already rendered the state-driven WebX shell; dynamic route parameters did not select a real project, and the API-backed plan/workspace screens were disconnected. This migration preserves that state rather than claiming that plan approval or URL-selected project editing works.

## Skills and documentation actually consulted

- `ponytail`: minimal incremental implementation, explicit boundaries and verification.
- `vercel-react-best-practices`: client boundaries, dynamic Monaco import, local fonts and hydration-safe state.
- `chrome-devtools` and `a11y-debugging`: browser/keyboard/accessibility verification guidance. Chrome MCP tools were not available in the discovered tool surface; actual automation used installed Playwright with Google Chrome.
- `web-design-guidelines`: bundled rules reviewed against the migrated header, layout and controls.
- `ponytail-review`: connected-code correctness/security/regression review.
- `next-dev-loop` was invoked but **not executed**: required `agent-browser` is absent from PATH. No global tooling was installed. Its prescribed workflow was stopped at preflight; independent production Playwright checks were used for the requested browser validation.
- `frontend-design` was unavailable; no claim of using it. Faithful migration followed the pinned source, not a new visual direction.

Installed Next.js 16.5.3 docs read before edits: `app/guides/preventing-flash-before-hydration.md`, `app/guides/lazy-loading.md`, and `app/getting-started/fonts.md` under `frontend/node_modules/next/dist/docs/`.

## Validation

Run in `frontend/`:

| Command | Actual result |
|---|---|
| `npm ci` | Passed; existing ESLint 10 peer-range warnings; audit reports two dependency findings. |
| `npm run lint` | Passed, no errors or warnings after fixes. |
| `npx tsc --noEmit` | Passed. |
| `npm run build` | Passed, Next.js 16.5.3/Turbopack; static homepage/projects, partial-prerender dynamic plan/workspace shells. |
| `node --test src/components/webx/header-contrast.test.mjs` | 12 passed, 0 failed, using migrated light/dark tokens. |
| `git diff --check` | Passed after removing a trailing blank line. |

The initial draft failed lint/type checks (wrong component export, effect-driven initialization and JSX escaping); those failures were corrected rather than suppressed.

### Browser evidence

Production app: `http://127.0.0.1:3100`; updated source: existing Vite server at `http://localhost:5174`, source checkout HEAD verified as `c361408`. A separate Vite launch at 4173 was refused by Vite's process lock; the existing server was used without bypassing the lock.

Reproduce from repository root with an already installed Playwright:

```sh
PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs \
  node docs/frontend-enhancements/browser-check.mjs
```

Override `TARGET_URL`/`SOURCE_URL` when needed. No browser-testing dependency was added to the application. The run uses installed Playwright 1.65.2 with Google Chrome, DPR 1, at desktop 1920×1080, mobile 390×844 and tablet 820×1180, in both themes. Captures wait for local fonts and editor readiness; reference and target homepage captures use reduced motion for stable comparison.

Machine-readable results: `docs/frontend-enhancements/browser-results.json`: **36 passed, 0 failed**. Console warnings/errors and uncaught page/hydration errors: **0**. Thirty source/target layout measurements record no horizontal document overflow.

Covered:

- All four baseline route URLs return HTTP 200 and render the enhanced shell (not API-backed project/approval completion).
- System light/dark initialization, toggle persistence across reloads, correct pre-hydration dark surface while Next.js bundles are withheld, invalid stored values, blocked storage, and usable toggles with blocked storage.
- All four header links, active resource views, disconnected auth notice, mobile menu opening/link selection/Escape focus restoration, skip-link keyboard navigation and visible focus.
- Empty form rejection, local project creation/search/reopening, lazy Monaco load, actual keyboard editing, edits surviving Preview → Code, terminal tabs, disabled publishing, sidebar collapse/expand, both device toggles and ordinary mobile Preview clicks.
- Reduced-motion animation suppression.

**26 new full-page screenshots** are in `docs/frontend-enhancements/screenshots/`:

| State | Target | Updated Vite reference |
|---|---|---|
| Desktop home | `next-desktop-{light,dark}.png` | `vite-desktop-{light,dark}.png` |
| Mobile home | `next-mobile-{light,dark}.png` | `vite-mobile-{light,dark}.png` |
| Tablet home | `next-tablet-{light,dark}.png` | `vite-tablet-{light,dark}.png` |
| Mobile menu | `next-mobile-{light,dark}-menu.png` | — |
| Workspaces | `next-{desktop,mobile,tablet}-{light,dark}-workspace.png` | — |
| Mobile-frame previews | `next-{desktop,mobile,tablet}-{light,dark}-preview.png` | — |

Six accessibility-tree snapshots are saved as `docs/frontend-enhancements/accessibility-*.txt`.

Visual review of desktop light, mobile dark and tablet light source/target captures shows matching hierarchy, wrapping, spacing and colors. Recorded homepage title x/y/width/height values match between source and target in all six viewport/theme combinations. The source captures include its Vite development-tool badge; the production Next.js captures do not. This is visual/geometry evidence, **not** a quantified pixel-similarity score. The mobile workspace topbar intentionally differs because its overlap was fixed.

Early browser attempts exposed a test-harness issue (targeting Monaco's hidden input instead of clicking its rendered editor) and the inherited mobile topbar overlap. The final run corrects the harness, uses real keyboard input, and passes without forced clicks.

### Security and readiness

- No backend, database, orchestration or sandbox code changed. No auth endpoints or pretend authenticated state were added.
- No secret, ZIP, dependency directory, build artifact or source archive is included in the intended changes.
- SVGs contain paths only; no scripts, foreign objects or external hrefs were found.
- Fixed inline theme script does not interpolate user data. A future strict CSP must authorize it with a nonce or hash; this repository currently does not supply that policy.
- `npm audit` reports existing DOMPurify advisories through `monaco-editor`: **one high and one moderate package finding**. No automatic force-fix/downgrade was applied; the suggested Monaco downgrade is outside this frontend migration. This remains a release follow-up, not a claim of a clean dependency audit.

## Known limitations and backend integration readiness

- Authentication, AI generation/chat, publishing, terminal execution and live runtime remain disconnected.
- Project creation is local and in memory. Reload loses projects/edits; preview is a static sample, not editor output. File tree and editor status indicators remain prototype-only.
- Shared prompt state and name-based local project identity remain inherited prototype debt. Existing API project IDs/contracts were not replaced with these local names.
- Legacy plan approval and real URL-selected workspaces still need deliberate reconnection through the preserved typed API client. No backend workflow can be verified without that service and agreed contracts.
- Theme choice is read from system preference at load until an explicit choice is saved; it does not subscribe to later OS preference changes or other-tab storage changes.
- Header contrast tests cover the 12 source solid-surface pairs, not every color combination in the complete workspace or static sample preview.
- Browser checks are Chrome-only, not a screen-reader certification or a comprehensive Lighthouse/axe audit. Human visual review remains required; no visual-similarity percentage is claimed.

## Git handoff

Remained on `feat/frontend-enhancements`. No cherry-pick, merge, branch switch, staging, commit, push or PR creation. All implementation and evidence remain uncommitted for human review.

### Changed-file inventory

Modified tracked files:

- `docs/FRONTEND_STATUS.md`
- `frontend/src/app/layout.tsx`
- `frontend/src/components/webx/WebxApp.tsx`
- `frontend/src/components/webx/webx-app.css`
- `frontend/src/components/webx/webx-fonts.css`
- `frontend/src/components/webx/webx-tokens.css`

New files:

- `docs/FRONTEND_ENHANCEMENTS_REPORT.md`
- `frontend/src/components/webx/SiteHeader.tsx`
- `frontend/src/components/webx/site-header.css`
- `frontend/src/components/webx/siteNavigation.ts`
- `frontend/src/components/webx/header-contrast.test.mjs`
- `frontend/public/webx-logo.svg`, `frontend/public/webx-studio.svg`
- `frontend/public/fonts/Inter-400.woff2`, `Inter-500.woff2`, `Inter-600.woff2`
- `frontend/public/fonts/SpaceGrotesk-500.woff2`, `SpaceGrotesk-600.woff2`, `SpaceGrotesk-700.woff2`
- `frontend/public/fonts/JetBrainsMono-400.woff2`, `JetBrainsMono-500.woff2`
- `frontend/public/fonts/OFL.txt`
- `docs/frontend-enhancements/browser-check.mjs`, `browser-results.json`
- Six `docs/frontend-enhancements/accessibility-{desktop,mobile,tablet}-{light,dark}.txt` snapshots
- The 26 screenshots enumerated by exact filename patterns in the browser-evidence table above

Final status: **6 modified tracked files, 50 untracked new files, nothing staged**. `git diff --stat` reports **779 insertions / 413 deletions across the 6 tracked files**; Git excludes new untracked files from that statistic. `git diff --check` passes. No historical migration report, route, API client/contract, package manifest or lockfile changed.

Review disposition: ready for human review of this frontend migration, not a production-release certification. Existing dependency advisories and disconnected backend capabilities remain explicit follow-ups.
