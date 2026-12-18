# SITE STUDIO — Frontend implementation context for OpenCode

**Purpose:** authoritative working context for the coding agent implementing the Site-Studio frontend. This is an implementation brief, not a design-generation prompt. Read it before touching the repository; follow its preflight, build order and acceptance checks. Preserve the instructions in the repository's existing AGENTS.md and applicable local skill instructions. If this file conflicts with newer explicit instructions from the owner, use the newer decision and record the difference.

**Current phase:** build the platform frontend first, then integrate the rest of the application. The user wants the actual application, not a disposable visual demo. A locally testable UI may use explicitly identified development fixtures while backend services are unfinished, but a fixture must never be passed off as a working generated application.

## 1. Source inventory and decisions

### Primary references

- Repository: https://github.com/Anu8hav/Site-Studio.git (private). On the remote inspection performed for this brief, the repository had zero commits/branches and default branch name `main`; contents API returned an empty-repository error. This does NOT establish the status of the user's local Windows workspace, which may already have a boilerplate or unpushed work. Inspect local Git state before creating anything.
- Capstone: `Team-3-Site-Studio_copy(1).pdf` — actual requirements, including F01–F12, service boundaries, permissions, tests, export gates. Do not confuse the capstone's generated target with the platform.
- Design specification: `Site-Studio-Stitch-Master-Prompt.md` — product/page inventory, interaction behavior, both themes and responsive expectations.
- Approved reference: `Site Studio guided website builder.png` and eight Stitch UI screenshots from the Site-Studio design conversation. The earlier purple, dark, developer-heavy concepts (`Site Studio workflow interface board.png` and `Site Studio multi-agent workspace mockup.png`) were rejected as unsuitable for beginners. Do NOT implement those.
- Latest useful export: `stitch_task_management_system (1).zip`. Contains eight static HTML pages plus shared design specification and image assets. The earlier `stitch_task_management_system.zip` contains only documentation; not the correct code reference.
- Shared design research: https://chatgpt.com/s/t_6b24ca59b5488191aac870d468822b78. Use Lovable, Cursor, Replit, v0 and Linear only for general interaction/design inspiration; the approved Site Studio is distinct.
- Agent setup and Development conversations: user intends to use OpenCode, with BigPickle as the coding agent/model option, Ponytail (also called Ponnytail in chat) and Unslop as design/development helpers. The user reported giving skill repository links to BigPickle and it was installing them, and asked about Elephant Goldfish and a browser/screen-viewing capability. Exact installation success, skill IDs, repository URLs and browser/GitHub tool names could not be recovered. Do not assert they are installed. Discover locally, verify, then invoke their actual documented interfaces.
- Developer is on Windows, previously planned to work in a VM, and has set up the GitHub collaboration system. A teammate is handling multi-agent and fine-tuning work. Frontend must therefore be modular with clear contracts and safe integration boundaries. Deadline is tight (next-day target in Development discussion). Prefer high-value end-to-end work rather than overengineering.

### Precedence

1. Explicit current user decisions (Next.js platform; warm ivory/forest-green beginner-first design; actual implementation; frontend first).
2. Current approved capstone requirements and source materials.
3. Actual repo code and verified backend OpenAPI contracts.
4. Approved Stitch screenshots for visual layout and interactions.
5. Stitch HTML for dimensions/tokens/content references only.
6. This file's suggested architecture, dependencies and implementation sequence, adjusted to the actual repo.
7. Older conversations that proposed Vite for the host, a frontend-only POC, public publishing or a purple theme are superseded. Vite remains the *generated application* target, not the Site-Studio host.

### Local reference staging (recommended, not an existing repo path)

Place the downloaded ZIP outside production source or extract it under `design-reference/stitch/`. Keep design documents and screenshot references under `design-reference/` or a user-approved external folder; don't automatically commit large reference assets. Do not extract over existing source. Copy originals without altering them.

ZIP content:

```
stitch_task_management_system/
  site_studio_design_system.md
  site_studio_stitch_master_prompt_09703e.md
  image_590cb0.png/screen.png      # previous reference board, not an exported page
  04_home_light/code.html
  04_home_dark/code.html
  08_plan_approval_light/code.html
  08_plan_approval_dark/code.html
  10_live_preview_light/code.html
  10_live_preview_dark/code.html
  12_code_workspace_light/code.html
  12_code_workspace_dark/code.html
  .../images/image_1.png          # repeated sample profile avatar
  .../images/image_2.png          # repeated coffee-shop photograph
  .../images/image_3.png          # repeated coastal photo for style thumbnail
```

Screenshots available in the design folder:
- Home: `image(1).webp` / `image(3).webp` (dark/light according to the screenshots shared in sequence).
- Plan: `image(4).webp` / `image(6).webp` (light/dark).
- Preview: `image(8).webp` / `image(10).webp` (light/dark).
- IDE: `image(20261218-065158).webp` / `image(20261218-065214).webp` (light/dark).
- Additional similarly named WEBPs in the folder are duplicate variants or ancillary screenshots. Open actual files and verify their theme/content before naming them; never rely solely on file ordering. The earlier generic `image.webp` is from Git setup, not an approved UI view.

Review all eight approved screenshots visually before coding. Compare light/dark in pairs. Reproduce spacing, proportions, typography, colors and controls, not literal sample data. Do not include the entire mockup as an image in the implemented app. No direct copy of the CDN Tailwind HTML or Google Material Symbols icon font; implement actual React components and consistent Lucide icons. Use the existing UI framework if present; avoid introducing a second one.

Image handling: the sample avatar is not the product's user; replace with account avatar or initials fallback. Coffee and coast assets are sample illustration content, not compulsory product assets. Keep a single copy of each if used in explicitly illustrative/test content. Generated application imagery lives in its own preview/workspace, not globally as host UI backgrounds. Never serve user-generated source from an uncontrolled public assets directory. Prefer project screenshots returned by trusted workspace APIs as project thumbnails, with safe placeholders when absent.

## 2. Mandatory agent workflow: discover and use the installed skills

Do not skip this section. Do not merely print “I used Unslop/Ponytail” without executing or reading their real instructions. Use installed tools in their intended way, not just as prompt words.

### Preflight: inspect actual runtime

- Read repository-root and ancestor AGENTS.md, local OpenCode configuration, and project-specific instructions. Inspect available skill/tool/MCP registrations using OpenCode's built-in discovery or skill tool, approved config locations and installed skill manifests. Check applicable global user config and project-level `.opencode` configuration if present. Read skill documentation/commands and verify actual names/versions. Do not dump entire config files if they might contain secrets; redact tokens and connection credentials. Do not install random packages or Git repos based on guessed names.
- Inspect `git status --short --branch`, `git remote -v`, `git branch -a`, current directory tree, package.json, lockfile, source files and existing test commands. Check Node and npm versions. Distinguish uncommitted local work from remote empty status. Inspect actual VM/OS path and command shell. Windows commands should work in PowerShell; do not blindly use Bash-only syntax.
- Verify availability of design/visual-review skills, memory/context workflow, browser automation/screenshot capability and GitHub integration. If tool unavailable, record as unavailable and use a supported alternative; if necessary ask the user for the actual installed skill name/config. Do not create or reconfigure a connector to acquire broad permissions without authorization.
- Write a short preflight note (in progress output or project status doc) with: actual skill names, installed/available/unavailable, task they will be used for, initial git status, existing dependency versions, branch, repo path, design asset path and plan. Do not reveal credentials or local personal info.

### Skills matrix — invoke actual installed tools, not hypothetical commands

| Workflow | Named helper/context | Required use |
|---|---|---|
| Design and UI polish | **Unslop** (user explicitly requested continuous use) | Load its real instructions before visual implementation. Evaluate composition, spacing, typography, repeated component patterns, visual noise, empty/loading states and mobile layouts against screenshots; repeat review after each screen batch. Correct issues; do not merely report them. |
| Implementation discipline | **Ponytail / Ponnytail** (user explicitly requested continuous use) | Discover its exact skill ID and read its actual instructions; apply its intended workflow throughout implementation, especially avoiding unnecessary complexity and reviewing changes. If it has a prescribed workflow, follow that rather than assumptions in this table. |
| Context retention | **Elephant Goldfish** (asked about; install status and purpose unverified) | Locate the actual installed capability and inspect manifest. If it is a memory/context helper, use it for durable decisions, hand-offs, blockers and resumable work; otherwise follow its actual documented purpose. Do not fabricate a tool call. If absent, keep concise project memory in a local status/decision log. |
| Browser visual verification | Installed browser/screen-viewing tool, e.g. verified Playwright/browser MCP/skill | Launch localhost, inspect real screenshots at 1440×1024 and 390×844, compare both themes, click core interactions, check errors and capture evidence. Use the actual discovered tool, not “GitHub” as a substitute for seeing a browser. GitHub integration does not itself render your local UI. |
| Git/repo hygiene | Installed GitHub/Git capability | Inspect current branch, review diffs, verify PR readiness; use local Git for source edits. Do not push, merge, reset, change branch protection, delete work or rewrite history without scope/authorization. |
| Official docs/dependencies | Installed documentation lookup/MCP if available | Verify APIs against installed package versions before generating code. Do not use outdated Next, shadcn, Monaco or Tailwind APIs. |
| Other applicable skills | Discover in preflight | Load only skills relevant to the actual task (design, code review, testing, accessibility, debugging). Follow their local instructions. Avoid pointless tool usage, overlapping agents modifying one file, or blindly running every installed skill. |

BigPickle is the user's agent/model choice, not an assumed reusable skill. Never assume its exact configuration or capabilities. State limitations honestly. If a requested skill is truly absent, do not stop all unrelated implementation; flag the missing check and use manual equivalent review. If its operation is essential and no substitute exists, ask the user for the correct installation or permission.

### Repeatable execution loop (every screen or feature)

1. Read approved reference and acceptance criteria; use relevant skills.
2. Inspect current component/token/route patterns before creating files.
3. Choose smallest coherent vertical slice. Plan real states and data boundaries.
4. Implement with typed props and accessible interactions; keep shared primitives reusable.
5. Run lint, type checking, relevant tests and production build as appropriate.
6. Launch actual frontend; test in both themes with browser/screenshot tooling and inspect errors/overflow. Perform Unslop review and fix discrepancies.
7. Review `git diff`; keep unrelated changes out. Record implemented vs unconnected features, tests, decisions and next step using the context helper if available.
8. Continue to next slice only after the previous one is usable. Do not mark complete based on code generation alone.

## 3. Product and architecture

Site Studio lets anyone describe an application, inspect/edit the plan, generate linked frontend/API/database files, test in an isolated preview, refine through conversation, inspect/edit source, approve changes and export a verified independent application.

**Design principle:** application builder with an integrated IDE, not a developer IDE with a chatbot. The first-time user sees a prompt and a straightforward next step; advanced functionality is progressively revealed.

### Host vs generated target (critical)

| Layer | Technology / responsibility |
|---|---|
| Site Studio host UI | Next.js App Router + React + TypeScript + Tailwind CSS. Runs its own frontend. |
| Platform workspace service | FastAPI/Pydantic; project persistence, membership, source snapshots, revisions, approvals, export. |
| Platform agent service | FastAPI/LangGraph; six agents, graph state, checkpoints, runs, streamed progress, cancellation. |
| Build/preview service | FastAPI; isolated builds, migration, tests, diagnostics, short-lived preview URL. |
| Platform backing services | PostgreSQL for memberships/revisions/approvals/checkpoints, Redis for jobs, private snapshot storage. |
| Generated application | Vite + React, FastAPI backend, PostgreSQL schema/migrations, seed data, independent tests and locks. A separate runtime and data boundary from host UI. |
| Observability | Server-side sanitized LangSmith trace links, runs and build evidence, not browser-held raw secrets. |

The six agents: Supervisor, Architecture, Code Generation, Testing, Debugging, Code Quality. Supervisor handles intent/approval/control; architecture specifies entities/pages/API/tests; code generation emits candidate patches; testing verifies actual behavior; debugging repairs at most twice; quality checks blocking issues. User-facing milestones are plain language; technical timeline exposes the actual roles.

Role behavior: Creator/owner can generate, approve, restore, export and manage authorized project members. Developer can inspect and edit, request changes and prepare candidates, not export without authorization. Reviewer/tester can read preview, compare, run predefined checks and comment/record feedback, not modify source or grant access. Platform admin manages models/quotas/templates/service health and sanitized traces; admin alone must not grant access to private project source. UI permissions complement, never replace, server enforcement.

## 4. Dependency plan and bootstrapping

Use the current scaffold/lockfile if present. The repo is empty remotely as verified, but may have work locally. Do not re-run create-next-app in an existing frontend. Use npm unless the actual repository uses another package manager. Avoid mixing npm, pnpm, Yarn lockfiles. Don't alter major versions without checking compatibility.

### Recommended platform stack and rationale

| Package/tool | Role | Stage |
|---|---|---|
| next, react, react-dom, typescript | App Router and typed UI | Scaffold |
| tailwindcss + correct version-specific PostCSS integration | Semantic color/spacing tokens and responsive layout | Scaffold |
| shadcn/ui component source | Accessible primitives (button, input, textarea, dialog, tabs, dropdown, sheet, tooltip, separator, scroll area, checkbox, command, accordion, resizable) | Foundation |
| lucide-react | One outline icon system; replace Stitch Material Symbols | Foundation |
| next-themes | System/light/dark, no flash, persisted user preference | Foundation |
| clsx, tailwind-merge, class-variance-authority | Shared class merging and UI variants; may already be installed by shadcn | Foundation |
| react-resizable-panels | Resizable chat/file/editor/terminal panes (use compatible shadcn resizable wrapper if available) | Workspace |
| @monaco-editor/react + monaco-editor | Actual editor, models, selections, diagnostics, diff and TS/Python highlighting | Workspace |
| @xterm/xterm, @xterm/addon-fit | Only if real terminal/output integration warrants it. Start with accessible read-only logs for build output; no pretend shell. | Later workspace |
| @tanstack/react-query | Server-state cache/retry/invalidation when API integration begins; optional if simpler fetch is enough | Integration |
| zod | Validate external contracts and form data; don't duplicate server authority | Integration |
| react-hook-form | Optional complex forms only if necessary, not for every simple prompt | Integration |
| zustand | Optional small workspace UI store if shared state genuinely warrants it; do not duplicate server data or create global mega-store | Workspace as needed |
| react-markdown + remark-gfm | Optional safe chat text/markdown; raw HTML disabled or sanitized. Never execute model output. | Chat |
| @playwright/test | Local e2e/screenshots if available, use installed browser tool otherwise | Verification |
| vitest + @testing-library/react + @testing-library/jest-dom | Optional targeted component/state tests aligned with repo's existing test runner | Verification |

Don't install Clerk/NextAuth/Auth.js, Prisma, Supabase, charting libraries, Sandpack, WebContainers, animation frameworks, theme UI kits or a browser-side LLM SDK simply because they appear in older suggestions. Confirm authentication/backend interface first. Generated full-stack previews must use the isolated server runner; Sandpack may only be optional for explicitly labeled static visual mock-ups if deliberately selected, never to claim verified FastAPI/Postgres behavior. Do not add a host PostgreSQL ORM if platform services own data.

### Bootstrap example (PowerShell; only if local repo is truly empty and owner agrees with conventional frontend directory)

```powershell
# Run inside the intended Site-Studio repo; verify remote/branch before creating files
git status --short --branch
git remote -v
git branch -a
node -v
npm -v

# Only if frontend/ does not already contain a scaffold:
npx create-next-app@latest frontend --typescript --tailwind --eslint --app --src-dir --use-npm
Set-Location frontend

# Check package.json and lockfile; install only missing dependencies.
npm install lucide-react next-themes
npx shadcn@latest init
# Add only components used; check availability and names with installed CLI.
npx shadcn@latest add button input textarea tabs dialog dropdown-menu tooltip separator scroll-area checkbox accordion sheet command resizable

# Workspace phase, when needed:
npm install @monaco-editor/react monaco-editor
# react-resizable-panels may already be installed by shadcn resizable.
# Optional following validated need/compatibility:
# npm install @tanstack/react-query zod
# npm install @xterm/xterm @xterm/addon-fit

npm run dev
```

These are examples, not confirmed executed commands. Verify create-next-app/shadcn CLI behavior from actual versions and existing project. Don't regenerate default boilerplate over user work. Do not auto-push. For an empty remote, coordinate first commit and team branch convention with owner (default `main` is configured but not yet materialized; no assumed branch names). Use a frontend feature branch only with owner-approved strategy. Avoid including node_modules, .next, coverage, .env files, caches, virtualenvs, large generated reference duplicates or built apps in Git. Keep dependency locks and safe .env.example. No secrets in client code.

## 5. Design system — mandatory visual target

Approved screenshots at 1440 × 1024 show minimal visual chrome, 56px top header, whitespace, warm neutral background, green buttons, and simple panels. The same layout and components adapt to dark mode; only tokens and suitable syntax colors change.

| Token | Light | Dark |
|---|---|---|
| background | #F7F6F2 | #151A18 |
| surface | #FFFFFF | #1D2521 |
| secondary surface | #EFEEE9 | #252E28 |
| elevated | #FFFFFF | #29332D |
| foreground | #232421 | #F0F2EB |
| secondary text | #60645D | #B7C1B8 |
| muted text | #6E716A | #9CAAA0 |
| border | #DADDD5 | #354139 |
| interactive border/focus | #747D72 | #809588 |
| primary | #235A46 | #9AD7B6 |
| primary foreground | #FFFFFF | #162B20 |
| primary hover | #194635 | #B5E5C7 |
| selected | #E0ECE4 | #304637 |
| selected foreground | #204D3C | #D4F0DC |
| success | #21643B | #A1DBAC |
| error | #A62D33 | #F5A4A5 |
| warning | #845B16 | #F4CD82 |
| info | #275E83 | #9BC9E6 |
| code background | #FAFAF7 | #181E1A |

Implement semantic CSS custom properties at root + dark theme, compatible with installed Tailwind version and shadcn conventions (e.g. background, foreground, card, muted, primary, border, ring, selected, code, status colors). Preserve tokens exactly unless contrast validation requires adjustment. No separate copies of page components for light/dark. Theme provider: system/light/dark, persist preference; avoid hydration mismatch or theme flash; theme selection accessible in profile dropdown.

Inter for UI, JetBrains Mono for code/logs/path/hash. Use font loader local assets or Next font setup compatible with deployment environment; do not introduce external CDN runtime dependency. Typography: desktop heading 32/40 at weight 600 for main prompt and plan; display/marketing 56/64; ordinary body 14/21 or 16/24; labels 14/20; technical metadata 12–13; code 13/20. Use accessible contrast and actual line lengths. Generated preview can have independent Fraunces/serif brand typography and theme; never apply host dark mode to preview DOM.

4/8 grid: 4/8/12/16/24/32/48/64 spacing. Header 56px; centered content max 1120px but prompt ~672px width and plan ~720px width per visual reference. Controls radius 8–12px, panels 12–16px, border 1px, slight tonal depth; avoid excessive shadows, gradients, glowing buttons, glass, oversized empty metrics, extra badges, template-style decorative copy or repeated huge headings. Use one clear CTA. Icon size 16–20px. Form/icon controls should meet keyboard accessibility and touch-size needs. Light/dark code colors must preserve readable syntax and diff lines. Motion 100–200ms, purposeful, reduced-motion support; no artificial animated progress percentages.

Improve screenshots intentionally: expandable multiline composer instead of truncated text; resizable/collapsible panels; clear export gate rather than enabled export with dirty files; real account avatar/initials; accessible tooltips and labels; mobile layout. Retain visual character, not screenshot bugs. Brand logo can use small original cube/folded geometry, consistent in both themes; don't replicate third-party logos or invent complicated animation.

## 6. Suggested repo architecture (adapt to actual workspace)

Keep frontend self-contained and integrate service code later without restructuring team branches. This is a proposed layout, not a command to replace existing organization.

```
Site-Studio/
  frontend/
    src/
      app/
        layout.tsx                 # theme, fonts, providers
        globals.css                # semantic tokens
        (public)/                  # landing/auth as appropriate
        (studio)/
          page.tsx                 # prompt-first home
          projects/page.tsx        # project library
          projects/[projectId]/
            plan/page.tsx          # approval flow
            workspace/page.tsx     # preview/code modes inside one shell
            settings/page.tsx
          settings/page.tsx
        (admin)/admin/             # authorized admin views only
      components/
        ui/                        # accessible shadcn primitives
        layout/                    # top bars, user menu, content shell
        project/                   # project card/list, prompt, clarification, plan
        workspace/                 # workspace shell, panes, toolbars
        chat/                      # messages/composer/attachments/context
        editor/                    # file explorer, editor, tabs, diff, diagnostics
        preview/                   # isolated preview controls
        runs/                      # build status, timeline, checks
        review/                    # change summary, conflict, revision history/export
      features/                    # feature-specific data hooks/services if useful
      lib/
        api/                       # typed clients/errors/adapters
        contracts/                 # verified schema/types
        permissions/               # UI capability derivation; not authorization
        utils.ts
      hooks/                       # cross-cutting hooks only
      types/                       # shared domain types, not duplicate contracts
    public/                        # host assets only
    tests/
    .env.example
    package.json
    package-lock.json
  # backend/services/ arranged by team; do not create/modify without scope
  design-reference/                # optional, not deployed as app
  docs/                            # handoff/contract/status if agreed
```

Route names are suggested; choose simple Next routing consistent with the actual repo. Keep workspace mode/selected tab as local state or query parameter when appropriate, without creating separate duplicated Preview and Code pages. Keep separate client components around Monaco, theme, resizable panels and SSE; prefer server components for stable shell where practical. Use dynamic/client-only editor loading to avoid SSR problems; don't load Monaco on home page. Don't put all code in one 1,000-line page. Keep shared UI primitive code separate from domain-specific logic.

## 7. Core implementation details — order of work

### Phase 0 — setup, tokens, components (first)

Finish preflight and identify actual repo branch. Build the actual theme, top header, logo, profile menu, shared buttons/inputs/segmented controls/cards/dialogs and responsive content shell. Fix default Next scaffold visuals. Explicitly test dark/light/system and keyboard focus. Ensure base route runs without backend. Provide an honest disconnected state if services unavailable; no fabricated account or saved data. Create sign-in/access shell only against agreed auth method or clearly unavailable service state. Do not implement ad hoc authentication.

### Phase 1 — Home and project flow

**Home screenshot:** header left Site Studio mark, right My projects and account. Main centered around upper-middle, 672px prompt area. H1 “What would you like to make?” Large, auto-growing multiline composer; placeholder meaningful. Footer segmented **Working app | Visual mock-up** with short description. Working app is default; mode indicates full frontend/API/data capability, visual mode labels simulated behavior. Attachment control only enabled if actual processing is implemented, otherwise absent or disabled with explanation. Build CTA primary, disabled with empty/invalid request; no hardcoded model choice. Starter prompts fill composer (do not submit without explicit action). Recent projects populated from service; empty panel with “No projects yet” and helpful instruction. Loading, offline, validation, retry, empty search states. Home is NOT a dashboard full of metrics.

Build action creates/opens real project through workspace adapter and starts clarification or plan generation when backend connected; never claim project persisted from component state alone. Handle repeat clicks/idempotency and pending mutation. Project identity and original prompt remain stable across reload. Projects library: list/grid, search, recent/draft/ready statuses, open/rename as authorized. Route access based on identity and project permissions.

**Clarification** asks only necessary missing questions (audience, pages, records, actions, validation). Preserve prompt. If unclear, ask visual vs working mode. If complete, skip needless questions. Keep choices editable.

### Phase 2 — Plan and approval

Reproduce 720px center layout: back/top progress indicator, mode label, heading “Here’s a plan for your app”, subtitle using actual proposed plan, two side-by-side cards Pages and Features & data, edit actions and checkboxes where edits valid, Technical contract expandable, style choices optional, Start building (approval) and Edit plan. Stack cards on mobile. Show fields and required/optional constraints, API operations and acceptance checks in technical drawer. If user changes field/validation, request updated contract; don't silently leave schema/tests inconsistent. Use actual plan revision ID/hash and authorization. Approval required before generation; no timed simulated transition disguised as real. If service not running, explicitly show unavailable instead of auto-generating static data.

### Phase 3 — Shared workspace shell and Preview mode

Project top bar: back, title/rename authorized, revision status, Preview/Code segmented switch centered, Plan/Changes/History/Build details access, contextual Review changes / Export app action. Device controls and refresh for preview only. Do not show irrelevant duplicated global sidebar. On narrow width, group lower-frequency links in labeled More menu.

Use resizable split:
- Preview mode: chat ~340–360px (approx 25%), preview remaining area. On screenshot 1440px: chat 360px, host padding 16px, preview fills right. Header 56px. Main content fills viewport `min-height:0` for scroll containers.
- Code mode: chat ~340px collapsible, file explorer ~220px collapsible, editor fills remaining. Terminal/diagnostics bottom drawer collapsed at first; expand/resizable. Save and export actions reflect real dirty/approval state.
- Mobile 390px: single focused view Preview/Chat/Code with no side-by-side tiny panes; drawer for files/details; device width controls adapt; keyboard accessible. Tablet one collapsible panel.

Chat stays connected across preview/code mode, same project/run/revision. Scroll message history, composer fixed within pane and grows to a sensible max, no clipping. Support pending messages, streamed progress, stop/cancel, errors, and contextual selected-file/line metadata. Prefer plain language and structured status results. Render generated text safely, not executable HTML. Chat-only/read-only requests must not cause a patch/build.

Preview: separate origin, sandboxed iframe restricted by agreed backend security policy. Never use dangerouslySetInnerHTML or eval for generated app. Only preview URL from authorized service response, limited scheme/origin; validate against configured allowlist and keep host cookies/secrets out. Host dark mode never changes app theme. Candidate vs accepted revision clearly shown; last successful accepted app remains available when generation fails. Desktop/tablet/mobile viewport controls and refresh adjust iframe container; don't confuse resizing with deploying. Handle loading, timeout, expired preview, no preview, navigation failure and missing services. Real CRUD/testing evidence from server, not from a hardcoded check list.

### Phase 4 — Actual IDE

Monaco, not styled code screenshots or a textarea pretending to be an editor. File tree with React frontend, FastAPI backend, migrations, tests and configs returned by authorized API. Nested folders, file search, open tabs and unsaved indicator, active path breadcrumbs; preserve model/selection/scroll per file and per revision, clean up models on close according to design. URI/path mapping stable and project-scoped. Read-only roles cannot edit. Support TS/JS/Python/JSON/CSS/SQL syntax as provided. Lazy load editor with focus/keyboard behavior and responsive height. Match light/dark through Monaco theme definitions. Selected lines passed as structured chat context (project, revision, path, range; only selected snippet as needed), not arbitrary whole repository. Save validated patch with expected revision; maintain dirty state until server confirms. When stale conflict return, preserve local buffer, display compare/retry/keep, no lost work. Save status from actual events.

Model diagnostics from server and editor language features; markers include severity, range, message, source. Click problems to open file and reveal line. Build output/test tabs use actual backend data and unknown/untested states. Terminal either actual bounded sandbox session via approved backend or clearly labeled read-only output; do not expose host shell or generate command execution API. No simulated npm output in production. Code review via Monaco DiffEditor, read-only until approved, display file list and original/modified models. Lazy load diff.

### Phase 5 — Build, agent run, diagnostics, testing

Use SSE/server-driven events; map stages to friendly status “Planning”, “Creating your app”, “Checking it works”, “Ready to review”. Show no fake percentage when unknown. Run statuses: queued/running/awaiting approval/succeeded/failed/cancelled/expired/budget stopped; match actual backend enums. Each event contains run ID, sequence, stage, state, timestamp; reconnect after last sequence, dedupe and ignore stale/cancelled runs. Do not start new job on reconnect. Correlate build ID, project ID, revision and authorized sanitized trace link; show elapsed time only if known. Detailed timeline with all six roles may reveal actual states, not fixed demo progression. Correctly handle cancel requested versus confirmed; discard late results from cancelled runs. Split progress from final approval: candidate verified but not accepted.

Failure: “This change couldn’t be built. Your last working version is safe.” Show actual issue/clickable diagnostic. Allow repair via service if budget remains; at most two retries per run (server enforces). If exhaustion/first build failure, offer next action without fake preview. Testing panel summarizes actual API/browser/database/test report, untested and failed statuses, quality blockers with file/line, no invented pass count. Trace outage should not make actual run success fake or vice versa; mark trace incomplete.

### Phase 6 — Review, conflict, history, verified export

Beginner-first changes summary, affected features/fields/tests, candidate vs accepted ID, approve/reject or request changes as authorized. Code details optional, inspect diffs file-by-file. Dependent changes require coherent rebuild/acceptance; no arbitrary partial approval if backend cannot support it. Reject preserves accepted source and preview. Stale candidate must require fresh compare; never auto-apply over manual edits. Restore creates a new revision with compatible synthetic snapshot, later revision still accessible, confirm and revalidate. No destructive reset.

Export primary action is **Export app**, not Publish (public deployment is unconfirmed optional future). Enable only when server confirms current passing approved revision, correct role, no release blockers and no relevant unsaved edits. Show actual reasons when disabled. Export includes generated UI/API, locks, migrations, synthetic fixtures, tests, sample config, startup guide; excludes credentials and private records. Backend verifies hash and approval, scans package and returns authorized download. UI handles progress/failure/retry, revision/hash metadata. No client-generated ZIP claiming server verification. Do not use test screenshots' enabled Export action on dirty state.

### Phase 7 — remaining pages and states

Implement from design system rather than delaying for more generated mockups. Public landing/sign-in/access, populated project home/library, workspace settings/members, profile/theme, review/restore, admin service health, model/config/quota/template management, benchmark/evaluation table, missing/unauthorized/offline/expired access. Use master prompt's 27 screen inventory; not all are separate routes (many are dialogs or modes). Prioritize F01–F12 and verified export over marketing pages/optional research UI. Use a single simple role-aware shell; admin separate nav/context. No unsupported signup/reset/invites/deployment/billing/fine-tuning UI. If invitation simulation is deliberately delivered, label it; four seeded roles suffice for assessment. Model keys belong on server, only configuration presence/masked status visible. Admin trace/evaluation data sanitized. Keep optional experiments and public hosting out of frontend critical path.

## 8. Data boundaries and integration contracts (coordinate with backend team)

Use an adapter/service boundary, not one fetch call spread through every component. Validate network responses where appropriate, strict TypeScript, normalized errors, AbortController for stale requests and cache invalidation. Avoid storing secret tokens in localStorage. Environment config only contains public client-safe settings; use server-only config or approved same-origin API gateway/proxy for upstream private services. No hardcoded VM IP, ports or credentials. Align CORS, origins, cookies/CSRF and auth contract with actual services. Next.js route handlers, if used, should be a thin BFF/proxy for auth/contract concerns, not duplicate the FastAPI business logic.

Known capstone endpoints (not a complete final OpenAPI contract):
- Workspace: POST /projects; GET /projects/{id}/files; PATCH /projects/{id}/files with validated expected revision.
- Agent: POST /runs (project ID, base revision, approved prompt, idempotency key) returns 202 + run ID; GET /runs/{id}/events streams; POST /runs/{id}/cancel requests cancellation.
- Build: POST /builds (immutable snapshot, named test profile); GET /builds/{id} returns migration status, API health, diagnostics and test results; successful response provides short-lived isolated preview link.
- Approval, plan, project/query, revision/history, restore, export, auth, permissions, diagnostics/trace detail endpoints need actual backend OpenAPI agreement. Do not fabricate paths or success semantics as if confirmed. Coordinate missing routes with teammate early.

Proposed **frontend view models** (not actual backend wire formats; map from verified schemas):

```ts
type AppMode = "working" | "visual";
type WorkRole = "owner" | "developer" | "reviewer" | "admin";
type RunStatus =
  | "queued" | "running" | "awaiting_approval"
  | "succeeded" | "failed" | "cancelled" | "expired" | "budget_stopped";
type CheckStatus = "passed" | "failed" | "not_run" | "running";

interface WorkspaceView {
  projectId: string;
  title: string;
  mode: AppMode;
  acceptedRevisionId: string | null;
  candidateRevisionId: string | null;
  role: WorkRole;
  permissions: { edit: boolean; approve: boolean; export: boolean; restore: boolean };
}
interface RunEventView {
  runId: string;
  sequence: number;
  stage: string;
  status: RunStatus;
  timestamp: string;
  message?: string;
  buildId?: string;
  repairAttempt?: number;
}
interface FileView {
  path: string;
  kind: "file" | "directory";
  language?: string;
  revisionId: string;
}
interface DiagnosticView {
  path?: string;
  line?: number;
  column?: number;
  severity: "error" | "warning" | "info";
  message: string;
}
interface CheckView {
  id: string;
  name: string;
  status: CheckStatus;
  evidence?: string; // authorized reference, not unredacted secrets
}
```

Never cast unknown network data to these without checking. Role names, statuses, revision format, event transport/auth and errors adapt from backend. UI state separate from server state: theme/pane sizes/device/tab/selection local; projects/roles/run status/approved revisions/tests/exports backend authoritative. Keep dirty editor buffer per path, not shared cache as saved source. Project route should survive refresh via backend. If using query cache, key by project+revision+identity and invalidate on approval/save; don't leak cache across user sessions. Avoid excessive abstraction: one service layer and a small workspace store is sufficient at first.

During frontend-only development: fixtures may reside under a clearly isolated `fixtures/` or development-only adapter, opt-in with visible “Preview of interface / Sample data” label; never silently fall back to fake success on backend failures. Ensure production build cannot use test fixtures as real backend. Include empty/loading/disconnected/unauthorized/error/409 stale states. Demonstrate navigation and interactions honestly. Never claim a CRUD/persistence/test passed unless verified against real service. Don't delay frontend entirely for backend; implement the UI and reconcile contracts promptly.

## 9. Security, accessibility, reliability

- Generated source is untrusted: no eval, unsafe HTML execution, host command running, arbitrary absolute/traversal paths. Preview restricted separate origin and iframe policy; server authority for isolation and permission. Never use broad allow-same-origin/allow-scripts combinations without verifying actual origin and policy.
- Resource limits/cancellation/repair limits enforced by services. UI shows budgets and states from service; no hidden retries producing duplicate runs. Idempotency keys stable per action, not per render.
- Honor role gates on every action; server authorization essential. Don't leak source, previews or credentials in unauthorized UI or logs. Use synthetic records only in evidence.
- Accessibility: visible focus, semantic landmarks, heading order, labels around icon controls, keyboard tab order, command menu/file search, accessible dialog focus and Escape; status communicated by text+icon. Readable color contrast, no forced theme. Form errors associated with controls. Announce important run completion/failure without flooding screen reader on every event. Responsive 390 and 1440 widths. Reduced motion.
- Performance: lazy Monaco/diff, memoize only measured hotspots, stable event subscriptions, avoid every token update rerendering editor, clean listeners on project change, virtualize very large file lists/logs only where necessary. Cache only authorized data. Use minmax/min-width:0/min-height:0 to prevent overflow.
- Do not commit or disclose env vars/tokens, generated private data, sensitive traces, dependency caches or host secrets. Respect reference asset licensing and user-approved reuse. Keep production dependency versions and lockfile deterministic.

## 10. Testing, visual review and acceptance gates

Use actual installed browser/screenshot skill after each major phase. Do not inspect only source code or take screenshots without actually reviewing. Capture and inspect home, plan, preview and code at 1440×1024, light and dark; compare approved screenshots side by side. Also inspect 390×844 (host viewport) and generated preview responsive sizes 390/1440 independently. Verify no horizontal overflow, clipped composer, confusing developer-heavy nav or text contrast problems. Ensure theme switching preserves layout and active context, doesn't recolor isolated app. Verify keyboard navigation and focus; no inert-looking clickable controls that silently do nothing.

Test actual interactions:
- Home: empty prompt disabled, sample fills prompt, correct mode, typing/newlines, project empty/loading/error, no duplicate submission.
- Plan: page/field edit, contract details, changed plan requires review, no generation before approval.
- Workspace: route navigation, chat persistence within app, preview/code switching, resize/collapse, file tree/tabs, editor dirty/selection/save, keyboard controls, mobile focused mode.
- Preview: actual URL, candidate vs accepted, device toggle, refresh, loading/error/expired states. Verify real CRUD/persist/reload when backend connected.
- Agent: ordered SSE, duplicate/out-of-order events, reconnection, cancellation, stale updates and backend unavailable; failure preserves last accepted preview.
- Review: diff, accept/reject, stale candidate conflict, dirty buffer preserved, permissions, restore creates new revision.
- Export: UI blocks unapproved/stale/failed/dirty/unauthorized states and enables only server-authorized eligible release.
- Security: deny reviewer writes, unauthorized export, cross-project requests; admin UI doesn't grant private file access. Verify via server integration, not UI gating alone.

Commands (derive from actual package.json): `npm run lint`, `npx tsc --noEmit`, `npm run build`, relevant test command (do not claim nonexistent script). Run e2e only when browser tooling installed. Record actual exit codes, failures, browser console issues, screenshots and whether each check was verified or deferred. Do not report production-ready while backend remains unconnected or browser verification blocked.

### F01–F12 mapping (assessment traceability)

| ID | Frontend capability | Observable integration evidence |
|---|---|---|
| F01 | Sign-in, persistent project/prompt/revision | Refresh/reopen same authenticated project |
| F02 | Clarification/working vs visual | Clear data/actions/validation, simulated mode honest |
| F03 | Plan edit and approve | Plan updates linked schema/API/tests; approval before build |
| F04 | Linked files/tree/candidate | UI, API, migration, tests visible from immutable snapshot |
| F05 | Isolated preview/test report | Real data persisted after reload; failure keeps accepted |
| F06 | Monaco edit/save/conflict | Heading edit visible, dirty tab preserved, stale save detected |
| F07 | Contextual code question | File/line-aware answer, no patch/build |
| F08 | Targeted change | Optional field across UI/API/schema/test, preserve old records/edit |
| F09 | Diff accept/reject | Reject leaves accepted source unchanged; coherent accepted changes rebuilt |
| F10 | Failure/repair | Diagnostics + no more than 2 attempts; controlled stop |
| F11 | History/restore | Restore new revision, retain later, compatible snapshot |
| F12 | Approved verified export | Download valid archive; start independently (backend evidence needed) |

## 11. Execution priorities and handoff

Deadline-driven order: (1) foundation/theme and verified dependency setup; (2) prompt + plan + projects; (3) shared workspace shell/preview/chat; (4) Monaco/file explorer/review/diagnostics; (5) typed service integration and SSE; (6) restore/export/roles/remaining states; (7) test/bugfix/production build. Integrate contracts as teammate services become available; don't wait until last minute or implement elaborate speculative API routes. It is reasonable to build a thin correct frontend and deepen behavior later, but don't shortcut critical approval, revision, security and verification semantics.

Each completed slice report should list:
- implemented paths and behavior
- skills actually invoked and evidence of visual review
- exact commands run and results
- backend contract assumptions and unresolved dependency blockers
- which features are connected vs explicit fixtures or not yet implemented
- changes not committed/pushed, current branch, safe next action

Keep implementation within frontend scope unless owner explicitly asks to modify services. Coordinate API types and branch boundaries with multi-agent and backend teammates. No massive refactor, overwriting others' work, or automatic push/merge. Prioritize actual working user flow over design variations. Ensure project docs list setup and run commands so team can reproduce.

## 12. Immediate task to the coding agent

Start now. Do not just return a plan.
1. Run skill and repo preflight, identify actual installed skill IDs and use them.
2. Inspect the approved visual references (not rejected concepts); establish the exact design tokens and shared components.
3. If no app exists, scaffold Next.js inside the approved frontend directory, preserving existing files and branch. Verify dependencies instead of installing everything.
4. Implement the first screen (home prompt) completely with both themes and all basic UI states; verify actual browser if available.
5. Implement plan approval and shared Preview/Code workspace shell as next slices. Build real Monaco integration and component reuse, then connect API contracts as supplied.
6. Run tests/build and visual inspection, fix the issues, and maintain concise handoff notes. Stop only for genuine blockers/authorization questions; report limitations honestly.

The eight approved screenshots are the visual baseline. The capstone defines behavior. The user wants a functional product, not a pretty static facade. Keep it calm, accessible, original and maintainable.
