---
name: diagrams
description: "Creates clear, consistent diagrams as code - flowcharts and process maps, swimlanes, org charts, timelines and Gantt charts, sequence and system architecture diagrams, mind maps - with Mermaid (or draw.io when hand editing is needed), one visual language for shapes, colours and direction, and a render check before handover. Use when the user asks for a diagram, flowchart, process map, org chart, timeline or architecture picture, or wants an existing diagram cleaned up. Not for data charts (use a plotting or BI tool), whole slide decks (presentation-deck) or architecture documents (technical-writing)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; mmdc (mermaid-cli) is optional for rendering."
---

# Diagrams

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Choose the type

| Question the reader asks | Diagram | Mermaid |
|---|---|---|
| What happens, in what order, with which decisions? | Flowchart | `flowchart TD` |
| Who does each step? | Swimlane flowchart | `flowchart LR` with one `subgraph` per role |
| Who reports to whom? | Org chart | `flowchart TD` |
| When does each part happen? | Timeline or Gantt | `timeline`, `gantt` |
| Which systems or people exchange messages? | Sequence | `sequenceDiagram` |
| How are the systems connected? | Architecture | `flowchart LR` with subgraphs, or `architecture-beta` (see Renderer version) |
| Which ideas belong together? | Mind map | `mindmap` |

Use Mermaid by default. Use draw.io (`.drawio`) only when users will edit the diagram by
hand or need exact positions.

* Mermaid `gantt` has no resources, no critical path and no working calendars, and
  `timeline` is not to scale. For a real schedule, use a planning tool and paste a picture.
* A Mermaid swimlane is a picture of a process, not a BPMN 2.0 model. If the client asks
  for BPMN, use a BPMN tool.

## Renderer version

The Mermaid version of the place the diagram will be shown (wiki, Git host, docs site,
`mermaid-cli`) decides which keywords work. Find it before using a newer diagram type:
render a block that contains only `info`; it shows the version (e.g. `v12.2.0`).

* `architecture` (no suffix) needs Mermaid 13 or later; `architecture-beta` works from
  11.1 and is still accepted in 13 as an alias. Write `architecture-beta` unless every
  target renders 13. Last verified: 2026-12-17 (mermaid.js.org syntax page).
* `@mermaid-js/mermaid-cli` 12.2.0 bundles Mermaid 12.2 and needs Node.js 22.13 or later,
  so it does not render v13-only keywords yet. Last verified: 2026-12-17 (mermaid-cli
  releases).
* When the target is older than the type you need, fall back to a flowchart with subgraphs.

## One visual language

* **Direction:** process flows go top to bottom or left to right, and the whole document
  uses the same direction. Arrows always point forwards. Loops go back explicitly.
* **Shapes:** rectangle for a step, diamond for a decision (label the exits Yes/No),
  stadium shape for start and end, cylinder for data stores.
* **Labels:** steps start with a verb ("Review request"). Decisions are questions ("Approved?").
  Keep each label under about 6 words.
* **Colour:** at most 3 colours plus grey, used for meaning (status, owner) and not
  decoration. Define them once with `classDef` and reuse them. Do not rely on colour
  alone; add a label too. For brand colours across a whole diagram, set them once in the
  frontmatter (`config: theme: base` with `themeVariables: primaryColor: ...`) instead
  of a class on every node.
* **Size:** about 15 nodes per diagram. Split anything bigger into an overview and detail
  diagrams. When edges cross badly, try the ELK layout (`config: layout: elk`) where the
  renderer supports it; many hosts do not.
* **Accessibility:** give every diagram that goes into a document `accTitle:` and
  `accDescr:` lines. Screen readers read them, and they force you to state what the
  diagram says. In a Word or PowerPoint file, put the same text in the image's alt text.
  `mindmap`, `sankey`, `block`, `kanban`, `venn`, `ishikawa` and `eventmodeling` have no
  such lines: adding them is a syntax error or draws them as nodes, so use only the alt
  text there. Last verified: 2026-12-19 (Mermaid 12.2 and 13.0 parsers).

```mermaid
flowchart TD
    accTitle: Request approval
    accDescr: Incomplete requests go back for information; approved and rejected requests both end with a notice.
    start([Request received]) --> check{Complete?}
    check -- No --> ask[Ask for missing information] --> check
    check -- Yes --> review[Review request]
    review --> decide{Approved?}
    decide -- Yes --> done([Notify requester])
    decide -- No --> reject[Record reason] --> done
    classDef warn fill:#fde68a,stroke:#b45309
    class reject warn
```

## Render and check

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/diagrams/scripts/mermaid_check.py docs/ --render      # every block in .md/.mmd files; exit 1 = findings
npx -y @mermaid-js/mermaid-cli -i diagram.mmd -o diagram.svg   # one diagram; fails on syntax errors
```

Run `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/diagrams/scripts/mermaid_check.py` first when a document holds several diagrams: it lists the
static mistakes below (`end` node ids, unquoted labels with brackets in any shape, over 15
nodes, `accTitle` missing or not supported, v13-only keywords) per block with its line number, and with `--render` also
renders each block with `mmdc` if it is installed.

* Render every diagram before handing it over, and look at the result. Check for
  overlapping labels, crossing lines that hide the flow, and unreadable text at the
  target size.
* Check the diagram against the source text: every step and decision exists, and
  nothing is invented.
* For slides or documents, export SVG (or PNG at 2x), and use the organisation's colours
  if a template is in use.

If `mermaid-cli` cannot download Chromium (offline, behind a proxy), point it at an
installed browser with a Puppeteer config file, `{"executablePath": "/path/to/chrome"}`,
and `mmdc -p puppeteer-config.json ...`; or use the `minlag/mermaid-cli` Docker image; or
paste the source into https://mermaid.live to check the syntax and export there. Only
paste into an online editor when the diagram is not confidential.

Hand over the source (`.mmd` or `.drawio`) together with the image, so the diagram can be
updated later.

## Pitfalls

* Labels with parentheses, brackets, `|` or quotes break Mermaid parsing; quote the label
  with no space before the quote (`A["Review (draft)"]`, `A{"Approved (yes)?"}`,
  `-->|"yes (late)"|`) and write a quote inside it as `#quot;`.
* A node id written `end` in lower case breaks a flowchart; capitalise it or use another
  id.
* In a swimlane, a `direction` set inside a subgraph is ignored once its nodes link to
  nodes outside it; set the direction on the whole flowchart.
* `click` callbacks run only with `securityLevel: 'loose'`, which most hosts do not allow;
  use plain links.

## Limits

* Mermaid places the nodes itself. You cannot fix positions or guarantee that no lines
  cross; for that, use draw.io.
* The same source renders differently between hosts and versions (fonts, spacing,
  supported keywords). Only a render on the target proves the result.
* Headless rendering uses the fonts of the rendering machine; labels may be cut or wrap
  differently on the reader's screen. Leave slack in long labels.
* draw.io files are compressed XML: they cannot be reviewed as a text diff. Keep the
  image next to them for review.
* `mermaid_check.py` is a static check: it does not parse the full grammar. Only a render
  proves the syntax.

## Resources

When the user asks for another tool than Mermaid or draw.io (a hand-drawn whiteboard
look, an AI draw.io editor), read [references/resources.md](references/resources.md).
