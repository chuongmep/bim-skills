---
name: ui-ux-design
description: "Designs usable interfaces for web apps, dashboards, add-ins and AI tools - understanding users and tasks, information architecture and user flows, wireframes to high-fidelity in Figma, layout, typography, colour and spacing systems, design tokens and a small design system, states (empty, loading, error, success), forms and data tables, dashboards, BIM and model-viewer interfaces (3D viewer with model tree and property panel, units and precision), AI and chat interfaces, accessibility (WCAG 2.2 contrast, keyboard, focus, target size, labels), usability testing, and handoff to developers. Use when the user designs or reviews a screen, app, dashboard, plugin dialog or AI interface, builds a design system, or wants an interface that does not look generic. Not for choosing and coding UI libraries and animation (web-ui-components), slide decks (presentation-deck), diagrams and flowcharts as graphics (diagrams), print graphics (illustrator, indesign) or marketing content (marketing plugin)."
license: MIT
---

# UI/UX design

## 1. Users, tasks, structure

* Who uses it, for which 3-5 key tasks, how often, on which device, with what expertise.
  For internal tools (add-ins, dashboards), watch one real user do the task today.
* Map the flow per task before drawing screens; remove steps, don't decorate them. Then
  information architecture → wireframes (grey boxes) → clickable prototype of the key
  flows → high fidelity on the design system.

## 2. BIM and model-viewer interfaces

* The usual layout is a 3D viewer with a model tree and a property panel. **Two-way
  selection sync** is the core requirement: selecting a row highlights the element in 3D
  and picking in 3D selects the row, with the selection count visible.
* A WebGL or canvas viewer is not reachable by keyboard or screen reader: every task done
  in the viewer must also be possible from a list or table (WCAG 1.1.1, 2.1.1).
* Show values in the project's units and precision (mm, m², 2 decimals as set), with the
  unit in the column header; never round silently. GUIDs, element ids and names must be
  selectable and copyable.
* Add-in dialogs (Revit and others) follow the host's light or dark theme (Revit has a
  dark UI theme since 2024; test both), never freeze the host for more than a few
  seconds, and show progress with **Cancel** for long runs.
* Filters and colour-by legends: state what is filtered and how many elements are hidden,
  so an empty view is not mistaken for "no issues".

## 3. Visual system

* **Spacing:** one scale (4 or 8 px base); consistent padding inside components.
* **Type:** one family (two at most), 4-6 sizes, clear hierarchy; body text 14-16 px on
  screen, line length about 60-80 characters.
* **Colour:** neutrals for most of the UI, one primary, semantic colours for success,
  warning, error, info; define light and dark from tokens.
* **Tokens:** name by role (`color.bg.surface`, `color.text.muted`, `space.4`), not by value,
  so themes and code share one source.
* **Not generic:** change the library defaults (radius, font, accent colour) through the
  tokens, and pick one signature element (a type pairing, an illustration or chart
  style) used on every screen; keep everything else plain.

## 4. Every state

Design empty (with the first action), loading (skeletons for content, spinner only for
short waits), partial, error (what happened, what to do), success, disabled, and
permission-denied states. Long names, many items and no items must not break the layout.

## 5. Common patterns

| Pattern | Rules |
|---|---|
| Forms | Labels above fields, one column, inline validation after leaving the field, clear required marks, keep input on error |
| Data tables | Right-align numbers with units, sticky header, sort and filter, row actions on hover plus keyboard |
| Dashboards | One question per view, key numbers first, consistent units and dates |
| AI and chat | Show what the AI can do, stream output, show sources and actions taken, easy undo, confirm destructive actions |
| Dialogs (add-ins) | One purpose, default button is the safe action, remember last settings |

## 6. Accessibility

Target **WCAG 2.2 AA** (W3C Recommendation, October 2023; also approved as the
international standard ISO/IEC 40500:2025, announced by W3C on 2025-10-21; last verified:
2026-12-17). WCAG 3.0 is still a W3C Working Draft (10 September 2026; last verified:
2026-12-19): do not target it for compliance. Contrast at least 4.5:1 body
text, 3:1 large text and UI parts; full keyboard use with visible focus; labels on every
input and icon button; no meaning by colour alone; respect reduced motion; text
resizable to 200 %. New in 2.2 and easy to miss in add-in dialogs and canvas tools:

* **2.4.11 Focus Not Obscured (Minimum):** the focused control is not hidden by sticky
  headers, toolbars or floating panels.
* **2.5.7 Dragging Movements:** everything done by dragging (canvas, sliders, reordering)
  also works with single clicks or taps.
* **2.5.8 Target Size (Minimum):** click targets at least 24 × 24 CSS px, or spaced so a
  24 px circle around each does not overlap another.

Check with an automated checker (axe in Playwright tests, see `web-ui-components`) and a
keyboard-only pass.

## 7. Review procedure (existing screens)

1. **Capture** each key screen at 2-3 widths (for example 375, 1280, 1920 px), light and
   dark, with real-length data.
2. **States:** for each screen, find or force empty, loading, error, success, disabled
   and permission-denied (§4). A missing state is a finding.
3. **Contrast:** check text and UI parts against §6 with a checker (axe or the browser
   DevTools contrast picker); record the measured ratio.
4. **Keyboard pass:** Tab through each key task with no mouse; note lost focus, traps,
   invisible focus and unlabeled controls.
5. **Task walk-through:** do each key task from §1; count steps and note where a user
   would hesitate.
6. **Report** by severity, one row per finding:

| # | Screen / state | Finding | Rule (§ or WCAG criterion) | Severity | Fix |
|---|---|---|---|---|---|
| 1 | Settings, error | Error text 2.9:1 on red | WCAG 1.4.3 | Major | Darken text token `color.text.error` |

Severity: **critical** blocks a task or excludes keyboard/screen-reader users; **major**
slows or confuses most users; **minor** polish. Fix critical and major before release.

## 8. Test and hand off

* Usability test with about 5 users per round on the key tasks; note where they hesitate.
  Five finds most problems only for qualitative tests with one homogeneous user group;
  with several roles (BIM manager, site engineer, client), test about 5 per role.
* Hand off: components and tokens named as in code, specs for states and breakpoints,
  motion specs (duration, easing), content rules. Build with `web-ui-components`.

## Limits

* This skill does not replace testing with real users, or an accessibility audit with
  people who use assistive technology.
* Automated checkers (axe) find only part of WCAG failures; legal accessibility duties
  depend on the jurisdiction and the type of organisation: check local rules.
* Design-system advice cannot fix a missing product decision: if the key tasks are not
  agreed, the screens will not be either.

## Pitfalls

* Screens designed with short placeholder data break with real names, long numbers and
  hundreds of rows: test every screen with real-length data and the empty state (§4).
* Status shown only by colour (red/green chips) fails WCAG 1.4.1 and colour-blind users:
  add an icon or text.
* Sticky headers, toolbars and floating panels can cover the focused control (WCAG 2.4.11).
* Canvas tools that work only by dragging fail WCAG 2.5.7: offer a click or keyboard way.
* A clean axe report is not an accessibility pass: axe finds only part of WCAG issues, so
  keep the keyboard-only pass (§6).
