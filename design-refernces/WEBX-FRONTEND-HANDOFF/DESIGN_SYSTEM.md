# WebX Studio — Design System (as implemented)

This documents the **actual** visual system in `src/index.css` and `src/App.css`. Values are taken from source.

## 1. Design intent (observed)

- Warm, paper-like workspace (parchment/sand surfaces) with deep navy ink accents.
- Calm, utilitarian "studio/tool" feel rather than glossy marketing UI.
- IBM Plex Sans for UI, IBM Plex Mono for code/meta.
- Subtle borders, low-radius corners, minimal shadow.
- Preview viewport intentionally switches to a dark slate backdrop to frame the light mock site.

## 2. Tokens (`src/index.css :root`)

| Token | Value | Usage |
|---|---|---|
| `--bg` | `#e4e1d0` | App background, main content, page surfaces. |
| `--bg-deep` | `#d9d5c2` | Defined (available for deeper surfaces); limited direct use. |
| `--surface` | `#ece9da` | Cards, inputs, search field, address bar. |
| `--surface-raised` | `#f0ede0` | Defined (raised surface option). |
| `--surface-soft` | `#dddbc9` | Soft panels (editor tabs bar, user message, editor workbench). |
| `--line` | `rgba(32, 56, 80, 0.12)` | Default borders/dividers. |
| `--line-strong` | `rgba(32, 56, 80, 0.24)` | Stronger borders (inputs/buttons/hover). |
| `--text` | `#203850` | Primary text. |
| `--text-secondary` | `#3d5268` | Secondary text. |
| `--text-muted` | `#627588` | Muted/meta text. |
| `--accent` | `#203850` | Primary action/focus/accent. |
| `--accent-soft` | `rgba(32, 56, 80, 0.1)` | Active nav/selected tints. |
| `--accent-text` | `#203850` | Accent text (brand mark, status). |
| `--danger` | `#b85c5c` | Defined; not visibly used in current UI. |
| `--radius` | `10px` | Cards/panels. |
| `--radius-sm` | `8px` | Buttons/inputs/smaller controls. |
| `--shadow` | `0 1px 2px rgba(32, 56, 80, 0.06), 0 8px 20px rgba(32, 56, 80, 0.06)` | Aside window/toast. |
| `--font` | `"IBM Plex Sans", ui-sans-serif, system-ui, -apple-system, sans-serif` | UI font. |
| `--mono` | `"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace` | Code/meta font. |
| `color-scheme` | `light` | Light form controls/scrollbars. |

## 3. Typography

### Font loading
`index.html` loads Google Fonts:
- `IBM Plex Mono:wght@400;500`
- `IBM Plex Sans:wght@400;500;600`

### Type scale / usage (observed)

| Element | Size | Weight | Line-height | Tracking/other |
|---|---:|---:|---:|---|
| Base/body | inherited (browser 16px) | 400 | normal | antialiased |
| Brand name | 15px | 600 | — | -0.01em |
| Nav item | 14px | 500 | — | — |
| Page kicker / welcome kicker | 13px | 500 | — | 0 letter-spacing |
| Page H1 / new-project H1 | 40px | 500 | 1.1 | -0.03em |
| Welcome H1 | clamp(40px, 4.8vw, 68px) | 500 | 1.06 | -0.035em |
| Page lead / welcome description | 16px | 400 | 1.7 | — |
| Body/buttons/inputs | 14–15px | 400–500 | 1.5–1.7 | — |
| Section title | 16px | 500 | — | — |
| Meta/small | 12–13px | 400–500 | 1.5–1.7 | — |
| Mono/meta (breadcrumbs status, window title, proof marks) | 12px | 400–500 | — | tabular-nums where noted |
| Mock hero H1 | clamp(36px, 4.2vw, 60px) | 500 | 1.06 | -0.035em |
| Mock lead | 17px | 400 | 1.75 | — |

## 4. Color usage map

| Area | Background | Text/border notes |
|---|---|---|
| App shell / main | `--bg` #e4e1d0 | primary text `--text` |
| Sidebar / topbar / file explorer / chat / code statusbar / browser toolbar | `#dcd9c8` / `#d7d4c3` / `#dddbc9` mixes | `--line` borders |
| Inputs/cards/surfaces | `--surface` #ece9da | `--line-strong` border |
| Primary button | `--accent` #203850 | text `#e4e1d0`; hover `#2d4a66` |
| Secondary/toolbar button | transparent | `--line-strong` border; hover tint `rgba(32,56,80,0.05)` |
| Active nav / selected file | `--accent-soft` / `rgba(32,56,80,0.1)` | text `--text` |
| Toast | `#d6d3c1` | strong border + shadow; success icon `#5f8a72` |
| Status dot | `#8a96a3` (draft), `#8fb39a` (live) | — |
| Preview viewport backdrop | `#1a2a38` | frames light mock site |
| Mock site (Commonplace) | `#e4e1d0` / `#fbfaf7` / `#dcdac9` | distinct internal palette (`#203850`, `#425a70`, `#5f7183`, `#c8c9bf` etc.) |

## 5. Spacing, layout, and radii

### Core spacing (representative)
- Page padding: `40px 48px` (default), welcome `56px 64px`.
- Sidebar: 240px wide, padding `16px 12px 12px`; collapsed 72px.
- Topbar height: 56px. Subpanel heading: 44px. Button min-heights: 40px (compact 36px).
- Grid gaps: 16px (project grid), 24–48px (welcome/layout sections), 12px (form/controls).
- Card padding: 20px. Form field gap: 8px.

### Radii
- `--radius` (10px): project cards, agent card, chat composer, checklist, toast.
- `--radius-sm` (8px): nav hover/active, buttons, inputs, address bar, mock CTA.
- 6–8px: small chips/icons/rows.
- Round: dots/avatars/pills.

### Borders & shadows
- Borders are consistently 1px solid `var(--line)` / `var(--line-strong)`.
- Shadow used sparingly: `--shadow` on aside window and toast; mock dashboard has its own `0 8px 24px rgba(32,56,80,0.1)`.

## 6. Interaction states

- **Focus visible**: 2px solid `var(--accent)`, outline-offset 2px for buttons/inputs/textareas/project cards (`.studio-shell ... :focus-visible`).
- **Hover**: sidebar/nav/buttons get subtle navy tint (`rgba(32,56,80,0.05)`); primary button darkens to `#2d4a66`; project card border strengthens and bg shifts to `#d7d4c3`; send button darkens.
- **Active/selected**: nav item and selected file row use accent-soft background; tabs use bottom border `2px solid var(--accent)`.
- **Disabled**: `cursor: not-allowed`; primary/toolbar disabled use `opacity: 0.45`.
- **Toast**: appears fixed bottom-right; auto-dismiss 2600ms.
- **Motion**: `transition: background-color 160ms ease, border-color 160ms ease, color 160ms ease` on buttons; `prefers-reduced-motion: reduce` disables animations/transitions globally.

## 7. Responsive breakpoints (exact)

| Breakpoint | Key changes |
|---|---|
| `<= 1280px` | Welcome becomes single column (aside left-aligned); workspace grid `220px / 1fr / 300px`. |
| `<= 1120px` | Projects grid 2 columns; workspace stacks chat panel below (full-width, min-height 320px); code workbench loses right border; preview stacks (assistant above, min-height 280px). |
| `<= 860px` | Sidebar forced to collapsed/icon-rail layout (72px) even without toggle state; page padding reduced; heading rows stack; project grid 1 col; mock features 1 col; mock hero/dashboard stack; mock nav wraps. |
| `<= 640px` | Welcome/page H1 down to 36px; welcome proof 1-col; topbar wraps; workbench becomes single column; file explorer becomes top block; controls stack; mock site padding reduced. |

## 8. Iconography & imagery

- Icons: `lucide-react` (stroked line icons) at 12–18px depending on context.
- Favicon: `public/favicon.svg` (dark rounded square + gold gradient chevrons) — note favicon palette differs from app UI palette.
- No product images in UI; preview uses CSS/SVG-less mock blocks.

## 9. Design-system migration notes

- Port tokens to CSS variables or Tailwind/theme tokens first; preserve exact hex/rgba values for fidelity.
- Keep IBM Plex Sans/Mono loading (Next.js `next/font/google` is a good equivalent).
- The mock preview has its own hard-coded color set inside `.mock-*`; treat as a nested "preview theme" if componentizing.
- There is light/dark mixing only in the sense of a dark preview canvas (`#1a2a38`) behind a light mock site; the app itself is light.
