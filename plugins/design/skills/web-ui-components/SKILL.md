---
name: web-ui-components
description: Builds web interfaces from component libraries and adds motion and graphics without the generic look - shadcn/ui as a base, animated component collections (Magic UI, Animate UI, React Bits, Cult UI, 21st.dev and others), dashboard and chart blocks, AI interface components, animation libraries (Motion, anime.js, Lottie, Shifty, TweenJS, Ola), 2D and 3D canvas graphics (Two.js, Konva, Lume), and choosing, combining and checking them for licence, accessibility, performance and maintenance. Use when the user builds or restyles a React or web UI, picks a component or animation library, adds motion, charts or canvas graphics, or wants a vibe-coded app to look less like every other one. Not for UX research and visual design decisions (ui-ux-design) or rendering videos from code (programmatic-video).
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

| Library | Good for | Note |
|---|---|---|
| Magic UI (magicui.design) | Animated landing-page blocks | shadcn-compatible |
| Animate UI (animate-ui.com) | Animated versions of common components | |
| React Bits (reactbits.dev) | Text effects, backgrounds, animated pieces | Copy per component |
| Cult UI (cult-ui.com) | Distinctive shadcn-style components | |
| 21st.dev | Community registry of components and prompts | Quality varies; review code |
| affectUI (affectui.com) | Interfaces for AI apps | Check maturity |
| Kobra (kobra.systems) | Motion for shadcn/ui | Check maturity |
| BoardUI (boardui.com) | Dashboard layouts | |
| Evil Charts (evilcharts.com) | Animated charts | Free start for charts |
| beUI (beui.dev) | Web and mobile components | Free start |
| Libraries.dev, Bencho, Transitions.dev | Borders, loaders, small blocks, transitions | Check licence |
| Reverse UI (reverseui.com) | Animated components | Paid |

Inspiration and prompt sites (Recordmee, Lounchpad) help with direction; do not copy a
whole design.

## 3. Animation libraries

| Library | Use |
|---|---|
| Motion (github.com/motiondivision/motion) | React and JS animation, layout and gesture animation; default choice for React |
| anime.js (github.com/juliangarnier/anime) | Timelines, SVG and DOM animation without a framework |
| Lottie (github.com/airbnb/lottie-web) | Play After Effects animations exported as JSON |
| Shifty, TweenJS, Ola | Small tweening engines for custom loops and canvas |

Motion rules: 150-300 ms for UI feedback, ease-out for entering, ease-in for leaving,
animate transform and opacity (not layout properties), one purpose per animation, and
respect `prefers-reduced-motion`.

## 4. 2D and 3D graphics

| Library | Use |
|---|---|
| Two.js | Simple 2D drawing for SVG, canvas or WebGL with one API |
| Konva | Interactive canvas: drag, select, transform shapes (editors, markups, floor-plan sketches) |
| Lume | 3D elements as HTML custom elements |

For domain viewers in the browser (3D models, maps, large documents or drawings), use an
engine built for that format, not a general canvas library.

## 5. Before shipping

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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
