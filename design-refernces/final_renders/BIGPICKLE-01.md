# Site Studio | OpenCode Build mode | Frontend execution 01

Start implementing now in the existing frontend/ Next.js app. Read frontend/AGENTS.md, applicable repository instructions and SITE-STUDIO-FRONTEND-CONTEXT.md at the repository root in full. Apply all engineering, accessibility, integration and testing requirements in that brief. This instruction replaces its old reference paths, screenshot filenames and visual precedence.

## Final approved renders

Open and visually inspect all eight WebP files under design-references/final-renders/ before styling. These are the owner's FINAL approved full-screen UI renders. Each filename matches its corresponding Stitch page directory.

- 04_home_light.webp and 04_home_dark.webp
- 08_plan_approval_light.webp and 08_plan_approval_dark.webp
- 10_live_preview_light.webp and 10_live_preview_dark.webp
- 12_code_workspace_light.webp and 12_code_workspace_dark.webp

Match the renders for composition, spacing, sizing, hierarchy, typography, color and controls. For visual conflicts the renders win. Keep behavior, accessibility, permissions and security from the brief. Use one component tree with semantic theme tokens. Rebuild the UI as interactive components. Never display the renders inside the app.

The existing export is at design-references/stitch/stitch_task_management_system/. Use each matching code.html and site_studio_design_system.md only as secondary implementation references. The files inside images/ are individual assets. The woman's portrait is a sample avatar, never a screen reference or the actual signed-in user. The coffee shop is example generated content inside the preview. The coastal image is a sample thumbnail. Ignore image_590cb0.png/ as a layout target. Never use the first image found recursively as the final design.

If a render is missing or your model cannot see images, try the available vision or browser tooling. Report any remaining gaps, use the corresponding HTML and written design spec provisionally, and continue independent work. Never claim a visual comparison you could not perform.

## Run the project workflow

1. Inspect Git status, branch, existing changes, package versions and lockfile. Preserve the existing scaffold and teammates' work. No reinitialization, backend edits, commits or pushes.
2. Discover actual OpenCode skills, plugins and MCP tools. Read and invoke every relevant installed capability using its documented interface. Apply Ponytail throughout implementation and review, Unslop before styling and after each screen, Elephant Goldfish for continuity if supported, Git/GitHub for read-only review, documentation tools for installed APIs, browser tools for interaction and screenshot review, and applicable accessibility, testing and debugging skills. Briefly report actual IDs, use and missing capabilities. Use available alternatives and continue. Never print credentials.
3. Implement sections 5–10 of the brief in order. Begin with shared tokens, Inter and JetBrains Mono, 56px header, theme persistence and keyboard-accessible primitives. Complete Home first. Match the 672px composer, auto-grow text, default Working app mode, editable starter prompts, validation, duplicate-submit prevention, draft preservation and honest recent-project states. Use one clear primary action.
4. After reviewing Home, continue through projects, clarification, editable Plan approval, shared Preview/Code workspace, real Monaco, builds, revision review, history and export gates. Keep chat and edits across mode switches. Use a single focused pane on phones. Keep generated previews isolated and independent of the host theme. Follow the remaining brief for supporting screens.
5. Connect agreed typed APIs where available. Preserve functional local interactions when disconnected. Explain unavailable actions. Never fake accounts, saved projects, builds, approvals or exports. Use isolated test fixtures for visual tests of states that require unavailable services.
6. After each screen run localhost, inspect both themes at 1440×1024 against the matching final renders and check 390×844 for usability. Compare alignment, wrapping, panel proportions, spacing, contrast and clipping. Test keyboard, focus, theme switching and core actions. Fix issues and inspect again. Record what was actually verified.
7. Run available lint, type checks, tests and production build. Review the diff. Update docs/FRONTEND_STATUS.md with completed work, actual tool usage, checks, limitations and pending integrations. Report results honestly. Continue past planning and through all unblocked milestones.
