---
name: web-ui-components
description: "Builds web interfaces from component libraries and adds motion and graphics without the generic look - shadcn/ui as a base, animated component collections (Magic UI, Animate UI, React Bits, Cult UI, 21st.dev), chart libraries (Recharts, Apache ECharts, visx), animation libraries (Motion, anime.js, Lottie, Shifty, Ola), 2D and 3D canvas graphics (Two.js, Konva, Lume), and choosing, combining and checking them for licence, accessibility, performance and maintenance. Use when the user builds or restyles a React or web UI, picks a component or animation library, adds motion, charts or canvas graphics, or wants a vibe-coded app to look less like every other one. Not for UX research and visual design decisions (ui-ux-design), chart choice for BIM data (bim-data-analysis) or rendering videos from code (programmatic-video)."
license: MIT
---

# Web UI components and motion

Design decisions (flows, tokens, states) come from `ui-ux-design`. Libraries change fast;
check each one's licence, last release and open issues before adopting it.

## 1. Base: own your components

* **shadcn/ui** (https://ui.shadcn.com): components copied into your repo on Radix and
  Tailwind; you own and edit the code. Set your tokens (colours, radius, fonts) first,
  or the app looks like every other shadcn app.
* Add other collections on top, one style direction at a time; mixing three animated
  libraries gives a noisy UI.

## 2. Component collections

Licences and activity checked on GitHub, December 2026. "MIT + Commons Clause" allows use
inside your app or site but not reselling the components themselves.

| Library | Good for | Licence |
|---|---|---|
| Magic UI (magicui.design, `magicuidesign/magicui`) | Animated landing-page blocks, shadcn-compatible | MIT |
| Animate UI (animate-ui.com, `imskyleen/animate-ui`) | Animated versions of common components | MIT + Commons Clause |
| React Bits (reactbits.dev, `DavidHDev/react-bits`) | Text effects, backgrounds, animated pieces; copy per component | MIT + Commons Clause |
| Cult UI (cult-ui.com, `nolly-studio/cult-ui`) | Distinctive shadcn-style components | MIT |
| 21st.dev (`serafimcloud/21st`) | Community registry of components and prompts; quality varies, review the code | MIT (repo); each component its author's |

Other collections appear every month. Before adopting one, find its source repository and
licence; if you cannot, treat it as inspiration only and do not copy code from it.

## 3. Charts

| Library | Use | Licence |
|---|---|---|
| Recharts (`recharts/recharts`) | React charts; the base of the shadcn/ui chart components | MIT |
| Apache ECharts (`apache/echarts`) | Large data sets, many chart types, canvas or SVG, any framework | Apache-2.0 |
| visx (`airbnb/visx`) | Low-level D3-based React primitives for custom charts | MIT |

Chart choice, colour and layout rules for BIM data: `bim-data-analysis`.

## 4. Animation libraries

| Library | Use | Licence |
|---|---|---|
| Motion (`motiondivision/motion`) | React and JS animation, layout and gesture animation; default for React (`import { motion } from "motion/react"`) | MIT |
| anime.js (`juliangarnier/anime`) | Timelines, SVG and DOM animation without a framework. v4 and later: `import { animate, stagger } from 'animejs'` (the v3 `anime({...})` default export is gone) | MIT |
| Lottie (`airbnb/lottie-web`) | Play After Effects animations exported as JSON | MIT |
| Shifty (`jeremyckahn/shifty`), Ola (`franciscop/ola`) | Small tweening engines for custom loops and canvas | MIT |

Motion rules: 150-300 ms for UI feedback, ease-out for entering, ease-in for leaving,
animate transform and opacity (not layout properties), one purpose per animation, and
respect `prefers-reduced-motion`.

## 5. 2D and 3D graphics

| Library | Use | Licence |
|---|---|---|
| Two.js (`jonobr1/two.js`) | Simple 2D drawing for SVG, canvas or WebGL with one API | MIT |
| Konva (`konvajs/konva`) | Interactive canvas: drag, select, transform shapes (editors, markups, floor-plan sketches) | MIT |
| Lume (`lume/lume`) | 3D elements as HTML custom elements | MIT |

For domain viewers in the browser (3D models, maps, large documents or drawings), use an
engine built for that format, not a general canvas library.

## 6. Before shipping

* Licence fits commercial use; paid components bought for the team.
* Bundle size and runtime cost checked (Lighthouse or the browser profiler); lazy-load
  heavy effects.
* Keyboard, focus and screen-reader labels still work after restyling (`ui-ux-design`).
* Reduced-motion and dark mode tested: in Playwright, `page.emulateMedia({ reducedMotion:
  'reduce', colorScheme: 'dark' })` before the checks below.
* Automated checks with Playwright (`@playwright/test`) on the key screens at 2-3 viewport
  widths: `await expect(page).toHaveScreenshot()` catches visual regressions (commit the
  baselines, update them only on intended changes, render them on the CI OS), and
  `new AxeBuilder({ page }).analyze()` from `@axe-core/playwright` should return no
  `violations`. Axe finds only part of WCAG issues; keep the keyboard-only pass.
* Agents can open and check the running app through Playwright MCP (navigate, snapshot,
  click, screenshot) instead of guessing how it looks.
* Copied component code reviewed, typed and owned like your own code.

## Pitfalls

* "MIT + Commons Clause" (Animate UI, React Bits) forbids selling the components
  themselves: a UI kit or template product cannot include them (§2).
* shadcn/ui with its default tokens looks like every other shadcn app: set colours,
  radius and fonts before adding components (§1).
* anime.js v4 has no default export: v3 code with `anime({...})` breaks after an upgrade;
  use `import { animate } from 'animejs'` (§4).
* Animating layout properties (width, height, top) causes jank: animate transform and
  opacity, and respect `prefers-reduced-motion` (§4).
* Screenshot baselines rendered on another OS than CI fail on font rendering: generate
  them on the CI OS (§6).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
