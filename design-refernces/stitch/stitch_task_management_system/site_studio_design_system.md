---
name: "Site Studio"
description: "Warm ivory and forest green design system for Site Studio, an AI-powered application builder with an integrated IDE."
---

## Overview

Site Studio is a calm, trustworthy creative workspace that happens to contain a powerful IDE. It serves both first-time builders who have never written a line of code and experienced developers inspecting generated full-stack code. The aesthetic pairs a warm ivory canvas and crisp white panels with deep forest-green actions, approachable sans-serif typography, and progressive disclosure—keeping the initial experience spacious and preview-led while keeping source code, diffs, and diagnostics one click away.

## Colors

The palette is anchored in warm paper-ivory surfaces and deep forest-green interactive accents, with a complementary dark mode built on deep botanical slate rather than pure black. Semantic status colors are paired with icons and text labels so color is never the sole indicator.

```yaml
colors:
  light:
    bg: "#F7F6F2"
    surface: "#FFFFFF"
    surface-secondary: "#EFEEE9"
    surface-elevated: "#FFFFFF"
    on-surface: "#232421"
    on-surface-secondary: "#60645D"
    on-surface-muted: "#6E716A"
    border: "#DADDD5"
    border-interactive: "#747D72"
    primary: "#235A46"
    on-primary: "#FFFFFF"
    primary-hover: "#194635"
    selected: "#E0ECE4"
    on-selected: "#204D3C"
    success: "#21643B"
    error: "#A62D33"
    warning: "#845B16"
    info: "#275E83"
    code-bg: "#FAFAF7"
  dark:
    bg: "#151A18"
    surface: "#1D2521"
    surface-secondary: "#252E28"
    surface-elevated: "#29332D"
    on-surface: "#F0F2EB"
    on-surface-secondary: "#B7C1B8"
    on-surface-muted: "#9CAAA0"
    border: "#354139"
    border-interactive: "#809588"
    primary: "#9AD7B6"
    on-primary: "#162B20"
    primary-hover: "#B5E5C7"
    selected: "#304637"
    on-selected: "#D4F0DC"
    success: "#A1DBAC"
    error: "#F5A4A5"
    warning: "#F4CD82"
    info: "#9BC9E6"
    code-bg: "#181E1A"
```

## Typography

Site Studio uses **Inter** for all platform UI, headings, and body copy, and **JetBrains Mono** with tabular figures for code, file paths, terminal output, and revision hashes. Generated website previews (such as Riverside Coffee) may use **Fraunces** as an editorial display serif inside the isolated preview frame.

```yaml
typography:
  display-lg:
    fontFamily: "Inter"
    fontSize: 56px
    fontWeight: 600
    lineHeight: 64px
    letterSpacing: -1.2px
  display-lg-mobile:
    fontFamily: "Inter"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 38px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Inter"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 40px
    letterSpacing: -0.6px
  headline-md:
    fontFamily: "Inter"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.4px
  title-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.1px
  body-lg:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.1px
  code-md:
    fontFamily: "JetBrains Mono"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  code-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  preview-serif:
    fontFamily: "Fraunces"
    fontSize: 40px
    fontWeight: 600
    lineHeight: 44px
    letterSpacing: -0.5px
  preview-serif-mobile:
    fontFamily: "Fraunces"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.3px
```

## Layout & Spacing

Desktop screens target a 1440px canvas with a slim 56px top bar, 24–40px page gutters on centered flows (max content width 1120px), and compact 12–16px spacing inside split workspace panels. A 4/8px spacing scale governs all padding and gaps.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
  3xl: 48px
  4xl: 64px
```

## Elevation & Depth

Hierarchy relies on tonal surface stepping (`bg` → `surface` / `surface-secondary`) and crisp 1px borders (`border`) rather than heavy drop shadows. Shadows are reserved strictly for floating menus, popovers, and modal dialogs. No glassmorphism, backdrop blur, or decorative gradients.

## Shapes

Controls use 8–12px radii and panels use 12–16px radii for an approachable yet structured feel. Avoid making every element pill-shaped; reserve `full` for status dots, avatars, and segmented toggle indicators.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is quiet and purposeful. Interactive state changes land in 100ms, while panel drawers and modal overlays enter with a 200ms decelerating curve. Respect `prefers-reduced-motion` and animate only `transform`, `opacity`, and color.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Warm, plain-spoken, and direct. Explain what happened and what to do next in human terms ("Your app is ready to review", not "Graph execution finished").
- **Capitalisation:** Sentence case for all headings, buttons, tabs, and labels.
- **Actions:** Verb-first labels (`Build`, `Start building`, `Export app`, `Review changes`).
- **Honesty:** Clearly distinguish working applications from visual mock-ups, and accepted revisions from unapproved candidates.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
