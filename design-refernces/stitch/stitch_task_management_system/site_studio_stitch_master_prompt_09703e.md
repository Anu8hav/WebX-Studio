# SITE STUDIO — Master UI/UX design prompt for Google Stitch

## 1. Your role and assignment

Act as a senior product designer, interaction designer, UX researcher, design-system architect and frontend specialist. Design a COMPLETE, high-fidelity, desktop-first responsive web application called **Site Studio**. Produce individual, implementation-ready screen mockups—not a single collage, marketing concept, or a generic dashboard. Create every screen and state specified below as part of one coherent design system, with matching light and dark versions.

Site Studio is a natural-language, AI-powered application development platform. Its users can describe an idea, approve a plan, generate functioning frontend, backend and database code, test the result in an isolated preview, iterate by talking to AI, inspect or manually edit source, review changes, recover previous versions and export an independent working application. Six specialized AI agents work behind the scenes.

The product must serve people who have never written a line of code AND experienced developers. **Design an application builder with an integrated IDE, not an IDE with an integrated chatbot.** The beginner's primary experience is prompt → understandable plan → working preview → refine → review → export. Technical capabilities are available through progressive disclosure, not through a crowded initial interface.

Use the attached approved concept artwork, if supplied, as the PRIMARY visual direction: warm ivory background, forest-green accents, approachable typography, minimal navigation and a spacious preview-led workflow. Improve the visual polish, usability and consistency while preserving that spirit. Do not imitate the exact visual identity or proprietary interface of any existing product. You may learn from natural-language builders, browser IDEs and professional productivity tools, but the result must unmistakably be Site Studio.

## 2. Product rules and technical context

- This is a serious working development platform, not a pretend UI generator.
- Platform frontend: Next.js App Router, React, TypeScript, Tailwind CSS, shadcn/ui-compatible primitives, Lucide icons, Monaco Editor, xterm.js-compatible terminal, resizable panels.
- Platform backend: three FastAPI services (workspace, agent orchestration, build/preview), LangGraph, LangSmith, PostgreSQL, Redis. These are implementation context; do not advertise them to beginners on every screen.
- Required generated target: Vite + React frontend, FastAPI backend, PostgreSQL database, migrations, seed data and tests. Do not confuse the platform's Next.js frontend with the generated application's Vite/React frontend.
- Support two explicit modes: **Working application** (default and full-stack) and **Visual mock-up** (simulated interactions, clearly labeled). Never imply simulated data was persisted or verified.
- Users must explicitly approve the initial plan; subsequent proposed changes are reviewable and rejectable. Only a passing, human-approved, current revision may be exported.
- Do not claim public hosting/publishing is supported by default. The primary completion action is **Export app**. If deployment is represented, clearly mark it as an optional future capability, not a working feature.
- Preserve accepted revisions even when a candidate fails, is cancelled or conflicts with manual edits. Never replace a working app automatically with a failed or unapproved candidate.
- Agent roles: Supervisor, Architecture, Code Generation, Testing, Debugging, Code Quality. Expose their names only in technical details. Allow at most two repair attempts per run.
- Model credentials are server-managed; never render real secrets, platform credentials, customer records or sensitive traces.

## 3. Experience principles

1. **One clear primary action per screen.** Use plain human language, not engineering jargon.
2. **Preview first.** Once building starts, the generated application is the visual focus. Keep the AI conversation connected to the project, plan, revision and current context.
3. **Power on demand.** Reveal code, file explorer, build logs, tests, agent trace, diffs and terminal through labeled tabs, drawers or expandable details. No separate beginner/pro account types; the same authorized user can switch views without losing state.
4. **Explain the next step.** “Your app is ready to review” is more useful than “Graph execution finished.” A failed build should say what happened, what remains safe and what to do next.
5. **Preserve context.** Switching views retains conversation, selected file, unsaved edits, preview size and active revision. Return navigation is understandable.
6. **Accessibility by design.** Target WCAG 2.2 AA, obvious focus, readable contrast, labeled controls, keyboard navigation, reduced motion, status text plus icon/color, descriptive errors and accessible modal focus behavior.
7. **No visual clutter.** No decorative metrics, excessive cards, fake AI badges, gratuitous gradients, glassmorphism, animated orbs, meaningless illustrations, oversized headings inside workspaces, or generic “SaaS dashboard” filler.
8. **Use honest sample data.** Illustrative content should be internally consistent and clearly distinguish actual UI intentions from example records. No pricing plans, public marketplace, billing or social feed unless explicitly approved as future scope.

## 4. Visual identity and paired themes

Create an original small abstract geometric mark, suggesting layered construction or a folded page. Pair it with the wordmark “Site Studio”; avoid resemblance to existing brand marks. Use the same mark in both themes. The light theme is the primary proposed visual direction; the dark theme is its complementary counterpart, not an unrelated purple cyberpunk design.

### Theme tokens

| Semantic token | Light theme | Dark theme |
| --- | --- | --- |
| App background | #F7F6F2 | #151A18 |
| Surface / panel | #FFFFFF | #1D2521 |
| Secondary surface | #EFEEE9 | #252E28 |
| Elevated surface / menus | #FFFFFF | #29332D |
| Main text | #232421 | #F0F2EB |
| Secondary text | #60645D | #B7C1B8 |
| Muted text | #70746C | #9CAAA0 |
| Decorative border | #DADDD5 | #354139 |
| Interactive border / focus outline | #747D72 | #809588 |
| Primary action | #235A46 | #9AD7B6 |
| On primary | #FFFFFF | #162B20 |
| Primary hover | #194635 | #B5E5C7 |
| Selected background | #E0ECE4 | #304637 |
| Selected text | #204D3C | #D4F0DC |
| Success text | #21643B | #A1DBAC |
| Error text | #A62D33 | #F5A4A5 |
| Warning text | #845B16 | #F4CD82 |
| Info text | #275E83 | #9BC9E6 |
| Code area | #FAFAF7 | #181E1A |

Use these as starting tokens and validate contrast for the actual text, controls and backgrounds. Adjust unsafe combinations; decorative borders must not be the sole indicator of control boundaries. Preserve semantic colors in every state. Color alone must never signify a status. Primary dark buttons have dark text. Avoid absolute black, sharp pure-white text everywhere or glowing neon.

### Typography and geometry

- Interface: Inter or a similar refined, legible sans serif; code, filenames, terminal, hashes: JetBrains Mono. Use tabular figures in timing/usage data.
- Marketing hero: 52–64 px desktop with tight but readable leading; app page titles 28–36 px; panel headings 15–18 px; ordinary UI 14–16 px; technical metadata 12–13 px. Avoid tiny primary labels.
- Use a 4/8 px spacing system: 4, 8, 12, 16, 24, 32, 48, 64. Page gutters 24–40 desktop; compact workspace panel spacing 12–16. Content max width for ordinary pages about 1120–1200 px.
- Buttons: 40–44 px standard, 48 px prominent onboarding controls. Use 44 px touch targets on mobile. Radius 8–12 px for controls and 12–16 px for panels; avoid making everything pill-shaped. Thin borders, almost no shadows except overlays and floating menus.
- Lucide-style outline icons, 16–20 px, consistent stroke. Use text labels for unfamiliar icons, and tooltips on compact icon-only tools. Reserve illustrations/photos for meaningful onboarding examples or generated website previews.
- The host platform's light/dark theme does NOT force the generated website's color palette. The isolated preview must preserve the generated site's own design and theme.
- Provide System / Light / Dark theme control in the profile menu and preferences. Same layout, content, hierarchy and interactions across modes. Design theme switching without flash or reflow.

## 5. Navigation and interaction architecture

### Public shell
Wordmark, restrained Product link, Sign in, Get started. Avoid a large persistent navigation tree. No invented subscription plans or fake logos/testimonials.

### Signed-in shell
A slim top header: wordmark links home; My projects; profile menu with appearance, account and sign out. Use breadcrumbs and contextual action placement. The home screen is the new-project prompt experience plus recent projects; never force a novice through a developer dashboard first.

### Project workspace shell
One consistent top bar: back to projects, editable project title, unobtrusive revision/save/build status, mode switch **Preview | Code**, contextual access to **Plan**, **Changes**, **History** and **Build details**; one primary action **Review changes** or **Export app** when eligible. Put less common controls in a labeled More menu; use progressive disclosure rather than listing every feature across the top.

Default split after an approved plan: left AI conversation about 320–380 px (resizable, collapsible); right preview occupies remaining space. Add desktop/tablet/mobile viewport controls, refresh, open preview only if supported, and a clear candidate/accepted revision selector. The preview viewport needs substantial usable room. On a narrow desktop, switch views instead of squeezing columns.

Advanced Code mode: retain the same project header and conversation context. Allow collapsing chat to maximize the editor. File explorer 210–240 px; Monaco editor fills remainder; bottom diagnostics/terminal drawer defaults collapsed and is resizable. Include breadcrumbs, tabs, unsaved dots, syntax highlighting, file search, editor selection context and save status. Do NOT duplicate global and project sidebars. On smaller screens use full-screen sheet/tab views.

### Permission differences
- Creator/project owner: chat + preview default, can approve, restore and export; can invite collaborators.
- Developer: code, diagnostics, context-aware chat, candidate creation and editing; export unavailable unless explicitly authorized.
- Reviewer/tester: read-only preview and code comparison, predefined test runs, comments and acceptance feedback; no source writes, no permission grants.
- Platform administrator: separate admin shell for model settings, quotas, approved templates, sanitized operational health and evaluation. Admin status alone does not grant access to private project files.
Design the visible action differences, not four entirely different products. Server authorization will enforce these rules.

## 6. Consistent example project and content

Use a single example across all project screens: **Riverside Coffee**, a warm, editorial coffee-shop website with a working menu catalog. Prompt: “Build a coffee shop website with a home page, menu, about page and contact page. Let me manage menu items and filter by category. Require a name and a price for each item.”

Initial plan: Home, Menu, About, Contact, Manage Menu; entity MenuItem with name and price required, category optional; endpoints list/create/update/delete; validation positive price; acceptance checks include create item, reload/restart persistence, edit, delete and invalid input rejection. Follow-up change: add optional description field. Preserve original records and a manually edited heading. Sample records: Flat White, Espresso, Cold Brew. Use synthetic IDs and revisions v1/v2/v3 consistently. A successful example may have passed all five checks; other views must show clearly labeled illustrative failures or pending checks, never invented claims about a real execution. The generated website preview should use authentic coffee photography, a tasteful display serif and a natural color palette. Site Studio itself remains restrained sans-serif.

## 7. Screen inventory — generate all screens individually

For _every_ numbered screen, generate matching Light and Dark desktop frames at 1440 × 900 or similar, named exactly with its ID and theme. Do not combine multiple screens into a single mockup. Where relevant, also generate listed narrow/mobile variants at ~390 × 844 and key interaction states. Design the full set as a single consistent product. Reuse the same project, visual assets, theme tokens, navigation, typography and component variants.

### A. Entry and project discovery

**01 — Public landing page**
Minimal header; confident hero “Make something that works.” Plain-language description of building full-stack apps without starting from code. Clear Get started + secondary “See how it works” link. One realistic product preview combining an AI conversation and coffee site, not a decorative dashboard. Below, compact three-step explanation: Describe → Build → Refine. Footer with relevant help and privacy links. No fake social proof or distracting animation.

**02 — Sign in**
Centered, calm authentication form with email, password, show/hide password, sign-in action, forgot password and link to create account only if enabled. Validation errors inline, loading and incorrect-credentials variant. Avoid crowded OAuth options unless implemented.

**03 — Create account / account access**
Name, email, password, create account and sign-in link. Include an invited-member/access flow variant for seeded accounts where self-registration is unavailable. Provide a password reset request and confirmation variant only if supported; otherwise keep recovery guidance simple.

**04 — First-time Home / prompt**
This is the most important entry screen. Spacious, centered “What would you like to make?” with one large multiline prompt composer, attach/reference control only if implemented, a Working application / Visual mock-up selector with concise explanation, primary Build button and three optional concrete example prompts (portfolio, feedback board, catalog). Recent projects area shows an inviting empty state for a new account. Do not ask beginners for a framework, provider, deployment architecture or model parameters. Advanced options are collapsed. Include filled and invalid/empty prompt states.

**05 — Returning Home**
Same prompt-first screen and shell, with 2–3 recent project thumbnails, names, last updated and draft/ready state; “View all projects.” A populated history should feel natural, not turn into a metric dashboard.

**06 — Projects library**
Search and filter (All / Draft / Ready), compact list or grid switch if useful, thumbnail/name/last updated/revision/status. New project. Project action menu: Open, Rename, Archive (only if implemented). Include empty library, no search results, loading, and unavailable project states. Offer a lightweight new-project creation dialog if name/starter must be chosen, rather than duplicating the Home experience.

### B. Guided creation

**07 — Clarify the idea**
Simple conversation or focused form asking only missing questions: who is it for, pages, records and actions. Show original prompt. Offer helpful defaults, and explain why an answer matters. Include working vs visual mock-up choice when ambiguous. Primary “Continue to plan.” No mandatory quiz when intent is clear.

**08 — Plan & approval**
Heading “Here’s a plan for your app.” Show editable Pages, Features, Data and Checks. Each item can be edited; show required vs optional fields in simple terms. Optional style selection with 3 small visual examples, not a complex design tool. Explain acceptance criteria in human wording. Expandable technical contract reveals entity schema, API operations, validation rules and linked tests. Editing a field visibly updates the proposed plan and related checks. Primary “Start building” approves the plan; secondary “Edit plan”/Back. Include validation and changed-plan state.

**09 — First build in progress**
Inside project shell, left conversation with original request and approved-plan summary. Right preview area initially shows a quiet build-progress state with plain milestones: Planning, Creating your app, Checking it works. No fake percentages for indeterminate jobs. Current step, elapsed time only if known, cancel action, expandable technical details. Render initial preview once available and label candidate. Include queued, paused-for-approval, reconnecting and cancelled variants; do not auto-start duplicate jobs after reconnect.

### C. Core workspace

**10 — Live Preview / candidate ready**
The signature Site Studio screen. Large Riverside Coffee website preview, conversational left panel, current working candidate indicator, device controls and review action. Conversation includes “Your app is ready to review. I checked these actions…” and a concise readable check summary. Preview controls do not crowd the page. Allow switching candidate vs accepted version; only appropriate revisions are shown. Provide refresh and responsive widths (390 and 1440). Show working app management page with an editable menu item and persistent-record verification in an alternate preview frame.

**11 — Accepted Preview + conversation**
Same layout after acceptance. Show current accepted revision, simple saved status, available Export app button if all release gates pass. User asks “Add an optional description to menu items.” AI explains intended scoped update; existing preview and heading remain intact until new revision approval. Include an example contextual read-only question state that does not trigger generation or patching. No redundant new-project nav.

**12 — Code workspace / focused IDE**
Same header, Code selected, slim left source tree (frontend/src, backend/app, migrations, tests, package/config files), tabs Path/File, editor with readable realistic React TypeScript. AI chat can collapse; selected code reference appears in composer. File save, dirty indicator, keyboard command menu, search, selection, tab close. No pretend AI code completion unless supported. Show side-by-side comparison accessible through Changes, not simultaneously crammed in. Include unsaved tab and manually edited heading state. Use Monaco-inspired functional conventions with original shell styling.

**13 — Diagnostics and terminal**
Code mode with resizable bottom drawer opened. Tabs Problems, Build output, Tests; optional interactive terminal only if actually supported in a sandbox, otherwise label as read-only output. Errors link to file and line. Distinguish lint, build, API, database and test diagnostics. Provide helpful explanation and “Try to fix” action, not arbitrary shell execution on host. Empty “No problems found” state. Show drawer expanded and collapsed.

**14 — Plan and project contract drawer**
Contextual view opened from project shell. Read current approved plan, target stack, fields, API operations and acceptance checks. Plain-language summary above collapsible technical details. Revision and approval badges only when meaningful, link to proposed plan edits. A reviewer can read/comment; only authorized creator can approve plan edits.

### D. Reliability, changes and verification

**15 — Build details / agent run**
User-friendly run detail heading and high-level progress, optional technical trace. Show all six agent roles in a vertical chronological timeline with status, current activity, elapsed time if known, files touched, test/build references, and sanitized log panel. Include run history, run ID, correlation/build ID, authorized LangSmith trace link, incomplete tracing message, unknown token/cost values when unavailable. Cancel active runs. Show success, running, paused, cancelled and budget-exhausted stop variants.

**16 — Build failure and recovery**
A reassuring but honest preview state: “This change couldn’t be built. Your last working version is safe.” Offer Show last working version, View issue, Try repair if remaining attempts permit. Illustrate invalid import with file and diagnostic as expandable details. Show attempt 1 of 2, successful retest, and exhausted 2-of-2 case (no endless retry). No fake success; failed candidates cannot be exported. If first build fails with no last good version, offer return to plan or fix rather than inventing a preview.

**17 — Review proposed changes**
Beginner-first summary: “Add a description to menu items,” list affected behavior, validation/schema impact, check outcomes and candidate versus accepted revision. Primary Approve changes, secondary Request changes/Reject. Explicitly communicate that rejection preserves accepted version. Progressive details reveal per-file changed status, checkbox selection when supported, side-by-side Monaco diff green/red with labels and line numbers. Dependent files must be accepted/rebuilt as a coherent set; avoid implying arbitrary selective acceptance is always safe. Include reviewer read-only comment/feedback layout and failed-check blocking state.

**18 — Test and quality report**
Dedicated workspace view/drawer. Summary of actual structured checks, status, readable explanation, affected requirement and trace/build reference. Include browser manual checklist, API test results, persisted data checks, lint/blocking quality findings with file and line, unresolved tests marked not run, synthetic fixtures clearly named. Show passed, failed and untested states, rerun predefined checks as authorized, click failed check to diagnostics. Do not imply a test passed just because UI generated.

**19 — Concurrent edit / stale revision conflict**
Conflict dialog or focused compare mode: explain newer changes exist and that the user's edits are preserved. Show current vs candidate base, diff, affected files and options Recompare changes, Keep my edit, cancel; do not silently overwrite. Reapproval/rebuild required for stale candidate. Preserve previous revisions. Include stale save and stale candidate cases.

**20 — Version history / restore**
Chronological revisions (v1/v2/v3), plain summary, author, date, status, saved/accepted labels, compare and inspect. Select two revisions for source diff; show previous working site preview. Restore confirmation states that it creates a new revision, uses a compatible synthetic data snapshot, and retains later revisions. Show restore success, validation failure and no history yet variants.

**21 — Export readiness and package download**
Accessible review/checklist and action: accepted current revision, passing checks, approval, source hash, secret scan and required files. Block and explain if stale, unapproved, failed or not verified. Package contents: UI, API, database migrations, synthetic seed data, dependency locks, tests, sample environment configuration, startup guide. No credentials or private records. Show export progress, completed archive name/download, timestamp, revision, integrity hash and failure/retry. Do not conflate export with production deployment.

### E. Settings, roles and administrative controls

**22 — Project settings and collaborators**
General settings (name, description if useful), members and roles, workspace-specific permissions, authorized invitation dialog with role summary and clear outcome. Creator/developer/reviewer role view differences. If real invites aren't implemented, label the invitation flow simulated. No dangerous deletion action without an explicit supported workflow.

**23 — Personal account and appearance**
Profile, theme System/Light/Dark, optional accessible preferences/editor defaults, sign out. Show theme preview swatches. No fake billing or unnecessary controls.

**24 — Admin overview & service health**
Clearly separate admin context and return link. Operational statuses for Workspace, Agent and Build/Preview services, recent sanitized run outcomes, known issues, tracing outage indicator, authorized trace explorer link. Distinguish healthy/degraded/down/unknown with text and icons. No private source or prompt content. Plain tables/lists; metrics only if actionable.

**25 — Admin model configuration, quotas and templates**
Show configured model identifier, allowed providers/endpoints, server-managed credential state (masked/never displayed), connection test outcome, max tokens/run duration, enforced two-repair policy, approved starter list/dependency profiles. Use labeled settings with save/revert and validation. Add no unsupported model controls. Admin only.

**26 — Evaluation & observability**
Authorized operational research screen; use a fixed five-task benchmark (catalog, task list, feedback board, reading list, expense tracker) with matched initial/final results, per-task evidence, run IDs, pass counts, retries, limitations, elapsed/token usage when known, unavailable cost if no rate card. Clearly label illustrative data. Show first-pass vs repaired results with a readable table or simple aligned bar chart. Mark unsuccessful, missing evidence and optional experiments. Include sanitized tracing incomplete state. This is secondary admin/operator UI, not a novice's home dashboard.

**27 — Access denied, not found and unavailable states**
Separate minimal branded screen variants for permission denied, missing project/page, expired preview session, offline/reconnection, and service unavailable. Explain safe next action (return to projects, retry/reconnect, open last saved revision or regenerate preview if allowed). Never disclose private workspace information in unauthorized states. Contextual errors should appear locally when possible, not always as full screens.

## 8. Responsive and accessible variants

Create mobile mockups for 01, 02, 04, 06, 07, 08, 09, 10, 11, 17, 18, 20 and 21 in both themes. Mobile prompt/action composer must remain usable above the keyboard; adapt nav to a labeled menu and recent projects to a simple list. In mobile workspace, use Preview / Chat / Code focused views; allow code inspection but do not compress a multi-panel desktop IDE into 390 px. Use a bottom sheet for device controls and technical details if appropriate. Modal actions remain visible without scrolling past large content. Include tablet workspace variant (~1024 px) with one collapsible side panel and no overflow. Generated application viewport selector tests a generated site's responsiveness independently from platform responsiveness.

Show representative states in the design system: hover, pressed, focus, disabled, loading, success, warning, error, empty, read-only, skeleton, offline, reconnection, active generation, awaiting approval, failed and cancelled. Use clear button labels, screen-reader-friendly names and textual error feedback. Design keyboard command menu (search files, switch preview/code, review changes), menus, dialogs, popovers, toasts and notifications in matching themes.

## 9. Output and quality checklist

- Produce a design-system board for Light and Dark first: semantic colors; type scale; spacing; buttons; inputs; composer; tabs; tooltips; dropdowns; panels; dialog; progress/status; diff rows; test rows; file tree; code syntax; loading and error states. Show contrast-aware samples.
- Produce Navigation Map and user-flow diagram with each screen linked. Keep user journey distinct from developer/admin workflows.
- Generate the 27 screen IDs as INDIVIDUAL named frames; generate separate variants when needed. Do not substitute one collage or a long page of unrelated cards. If generation limits require multiple batches, complete the core screens (04, 08, 09, 10, 11, 12, 16, 17, 20, 21) first, then the remaining IDs in order; use the established visual system across all batches. Keep an explicit inventory of completed and outstanding screens rather than omitting them.
- For each screen include a light frame and an equivalent dark frame with the same content and layout, plus stated responsive variants. Mark role-dependent, simulated, future and disabled states honestly.
- Reuse shared components and layouts. Where implementation/code export is provided, aim for reusable React components and tokenized Tailwind styling, not screenshot-as-background or hand-positioned pixel clones. Mockups are the deliverable; do not claim connected functionality.
- Avoid inventing nav items, model controls, subscriptions, business features or platform integrations beyond this brief.
- Check visual continuity: one brand, consistent component sizing, clear navigation, generous readable preview, no clashing themes, no unexplained technical controls on novice surfaces.
- Check the core requirement flow: sign in → persistent project → clarify intent → approve contract → generate linked source → preview/persistence → edit source → contextual chat → targeted changes → approve/reject → bounded repair → compare/restore → approved export. Make all steps discoverable.
- Final result should evoke a calm, trustworthy creative workspace that happens to contain a powerful IDE. A first-time user should understand what to do immediately, and an experienced developer should never need to leave the product to inspect what was generated.

Begin now by establishing the design system and four signature screens (Home, Plan, Preview, Code) in both themes, then extend that exact design language to the complete screen inventory.
