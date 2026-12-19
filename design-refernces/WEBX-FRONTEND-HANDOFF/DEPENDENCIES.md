# WebX Studio — Dependencies & Compatibility

Source: `package.json` / `package-lock.json` (npm). Versions below reflect `package.json` declarations unless noted.

## 1. Runtime dependencies

| Package | Declared version | Used in source? | Purpose | Migration notes |
|---|---:|:---:|---|---|
| `react` | `^19.3.1` | Yes | UI runtime. | Compatible with modern Next.js App Router (React 19). Keep a single React version in the host app. |
| `react-dom` | `^19.3.1` | Yes | DOM rendering (`src/main.tsx`). | In Next.js, rendering is framework-managed; remove direct `createRoot` bootstrap. |
| `@monaco-editor/react` | `^4.7.0` | Yes | Monaco code editor component in workspace. | **Client-only**. In Next.js use dynamic import with `ssr: false` (or lazy client boundary). Requires browser globals; avoid SSR render. |
| `lucide-react` | `^1.94.0` | Yes | Icons across all views. | Works in Next.js; prefer named imports already used. Consider central icon map if serializing project icons. |
| `axios` | `^1.22.0` | **No** (not imported in `src/`) | Likely intended for future API calls. | Safe to omit during migration unless APIs are added. If kept, isolate in client/server API layer. |

## 2. Dev dependencies

| Package | Declared version | Purpose | Migration notes |
|---|---:|---|---|
| `vite` | `^8.4.3` | Dev server/bundler. | Not needed inside Next.js host app; keep only if this prototype remains standalone. |
| `@vitejs/plugin-react` | `^6.3.1` | React transform for Vite. | Vite-only. |
| `@vitejs/devtools` | `^0.9.2` | Vite devtools integration (serve-only in config). | Vite-only/dev-only. |
| `@vitejs/devtools-rolldown` | `^0.9.2` | Vite devtools support. | Vite-only/dev-only. |
| `@vitejs/devtools-vite` | `^0.9.2` | Vite devtools support. | Vite-only/dev-only. |
| `typescript` | `~6.0.3` | Type checking. | Host Next.js app should use its own TS version; verify compatibility (TS 5.x is common in Next ecosystems). |
| `@types/react` | `^19.3.3` | React types. | Align with host React version. |
| `@types/react-dom` | `^19.3.0` | React DOM types. | Align with host React version. |
| `@types/node` | `^26.6.12` | Node types. | Align with host Node/runtime. |
| `eslint` | `^10.17.0` | Linting. | Host app may have own ESLint config/version; port rules selectively. |
| `@eslint/js` | `^10.0.1` | ESLint base JS config. | See above. |
| `typescript-eslint` | `^8.75.0` | TS ESLint integration. | See above. |
| `eslint-plugin-react-hooks` | `^7.1.1` | Hooks lint rules. | Useful in Next.js too. |
| `eslint-plugin-react-refresh` | `^0.5.8` | Vite/refresh lint rules. | Vite-specific; not needed in Next.js. |
| `globals` | `^17.15.0` | ESLint globals. | Optional. |

## 3. External/runtime assets (not npm)

| Asset | Source | Purpose |
|---|---|---|
| IBM Plex Sans (400/500/600) | Google Fonts (`index.html`) | Primary UI font. |
| IBM Plex Mono (400/500) | Google Fonts (`index.html`) | Code/meta font. |
| `public/favicon.svg` | local | Favicon. |
| `public/icons.svg` | local | Present, not referenced by source. |
| `src/assets/*.png|webp|svg` | local | Present, not referenced by `App.tsx` (template/unused assets). |

## 4. Compatibility notes for Next.js Site Studio migration

### Safe to carry over
- React component logic/JSX (mostly client-side state/UI).
- `lucide-react` icons.
- CSS tokens and styles (can be imported as global CSS or converted to modules/Tailwind).
- `@monaco-editor/react` (client-only).

### Needs adaptation
- **`src/main.tsx` / `index.html`**: replaced by Next.js app router/layout/fonts/metadata.
- **Vite config/plugins**: not used in Next.js.
- **Monaco**: load via `next/dynamic` with `{ ssr: false }`; consider controlling load to reduce bundle impact.
- **Font loading**: move to `next/font/google` for IBM Plex Sans/Mono (or keep `<link>` but prefer `next/font`).
- **Global CSS import**: `index.css`/`App.css` must be imported from app layout/global entry per Next rules.
- **TypeScript config**: use host project's TS config; this repo uses TS `~6.0.3` and bundler resolution.

### Potential conflicts / watch-outs
- **React version alignment**: host Next app must support React 19 APIs/patterns used (this code is simple and compatible).
- **Package name** is `frontend` (generic) — do not publish/confuse with host package.
- **`axios` unused**: avoid adding dead dependency to host.
- **ESLint version**: repo uses ESLint 10 flat config; host may differ.
- **No server components** currently: all UI is interactive/stateful; mark migrated interactive components with `"use client"` where needed.
- **Large single CSS file** (`App.css`, ~1796 lines): low risk functionally, but harder to maintain; splitting is recommended during migration.

## 5. Install / audit commands (for reference)

```bash
npm install
npm run dev
npm run build
npm run lint
```

No test script is defined.
