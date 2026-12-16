---
name: ui-ux-design
description: Designs usable interfaces for web apps, dashboards, add-ins and AI tools - understanding users and tasks, information architecture and user flows, wireframes to high-fidelity in Figma, layout, typography, colour and spacing systems, design tokens and a small design system, states (empty, loading, error, success), forms and data tables, dashboards, AI and chat interfaces, accessibility (WCAG contrast, keyboard, focus, labels), usability testing, and handoff to developers. Use when the user designs or reviews a screen, app, dashboard, plugin dialog or AI interface, builds a design system, or wants an interface that does not look generic. Not for choosing and coding UI libraries and animation (web-ui-components), print and presentation graphics (illustrator, indesign) or marketing content (marketing plugin).
---

# UI/UX design

## 1. Users and tasks first

* Who uses it, for which 3-5 key tasks, how often, on which device, with what expertise.
* Write each task as a job: "When [situation], I want to [action], so that [outcome]."
* Map the flow for each task before drawing screens; remove steps, don't decorate them.
* For internal tools (admin panels, add-ins, dashboards), watch one real user do the task today.

## 2. Structure

| Step | Output |
|---|---|
| Information architecture | Pages, navigation, naming in users' words |
| User flows | Steps, decisions, errors, exits per task |
| Wireframes | Grey boxes: hierarchy and layout, no colour |
| Prototype | Clickable key flows (Figma) for testing |
| High fidelity | Final visuals on the design system |

## 3. Visual system

* **Spacing:** one scale (4 or 8 px base); consistent padding inside components.
* **Type:** one family (two at most), 4-6 sizes, clear hierarchy; body text 14-16 px on
  screen, line length about 60-80 characters.
* **Colour:** neutrals for most of the UI, one primary, semantic colours for success,
  warning, error, info; define light and dark from tokens.
* **Tokens:** name by role (`color.bg.surface`, `color.text.muted`, `space.4`), not by value,
  so themes and code share one source.
* **Distinctive, not generic:** a clear point of view in type, colour and one signature
  detail (motion, illustration, data style) beats default component styling.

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

Contrast at least WCAG AA (4.5:1 body text, 3:1 large text and UI parts), full keyboard
use with visible focus, labels on every input and icon button, no meaning by colour
alone, respect reduced motion, text resizable to 200 %. Check with an automated checker
(axe in Playwright tests, see `web-ui-components`) and a keyboard-only pass.

## 7. Test and hand off

* Usability test with 5 users per round on the key tasks; note where they hesitate.
* Hand off: components and tokens named as in code, specs for states and breakpoints,
  motion specs (duration, easing), content rules. Build with `web-ui-components`.
