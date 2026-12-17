---
name: diagrams
description: "Creates clear, consistent diagrams as code - flowcharts and process maps, swimlanes, org charts, timelines and Gantt charts, sequence and system architecture diagrams, mind maps - with Mermaid (or draw.io when hand editing is needed), one visual language for shapes, colours and direction, and a render check before handover. Use when the user asks for a diagram, flowchart, process map, org chart, timeline or architecture picture, or wants an existing diagram cleaned up. Not for data charts (use a plotting or BI tool)."
license: MIT
---

# Diagrams

## Choose the type

| Question the reader asks | Diagram | Mermaid |
|---|---|---|
| What happens, in what order, with which decisions? | Flowchart | `flowchart TD` |
| Who does each step? | Swimlane flowchart | `flowchart LR` with one `subgraph` per role |
| Who reports to whom? | Org chart | `flowchart TD` |
| When does each part happen? | Timeline or Gantt | `timeline`, `gantt` |
| Which systems or people exchange messages? | Sequence | `sequenceDiagram` |
| How are the systems connected? | Architecture | `flowchart LR` with subgraphs, or `architecture-beta` |
| Which ideas belong together? | Mind map | `mindmap` |

Use Mermaid by default. The text is diffable and renders in Markdown, GitHub and many
tools. Use draw.io (`.drawio`) only when users will edit the diagram by hand.

## One visual language

* **Direction:** process flows go top to bottom or left to right, and the whole document
  uses the same direction. Arrows always point forwards. Loops go back explicitly.
* **Shapes:** rectangle for a step, diamond for a decision (label the exits Yes/No),
  stadium shape for start and end, cylinder for data stores.
* **Labels:** steps start with a verb ("Review request"). Decisions are questions ("Approved?").
  Keep each label under about 6 words.
* **Colour:** at most 3 colours plus grey, used for meaning (status, owner) and not
  decoration. Define them once with `classDef` and reuse them. Do not rely on colour
  alone; add a label too.
* **Size:** about 15 nodes per diagram. Split anything bigger into an overview and detail
  diagrams.

```mermaid
flowchart TD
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
npx -y @mermaid-js/mermaid-cli -i diagram.mmd -o diagram.svg   # or .png; fails on syntax errors
```

* Render every diagram before handing it over, and look at the result. Check for
  overlapping labels, crossing lines that hide the flow, and unreadable text at the
  target size.
* Check the diagram against the source text: every step and decision exists, and
  nothing is invented.
* For slides or documents, export SVG (or PNG at 2x), and use the organisation's colours
  if a template is in use.

If `mermaid-cli` fails to download Chromium (offline, behind a proxy), point it at an
installed browser with `PUPPETEER_EXECUTABLE_PATH=/path/to/chrome`, or paste the source
into https://mermaid.live to check the syntax and export the image there.

Hand over the source (`.mmd` or `.drawio`) together with the image, so the diagram can be
updated later.

## Pitfalls

* Labels with parentheses, brackets or quotes break Mermaid parsing; quote the label
  (`A["Review (draft)"]`).
* A node id written `end` in lower case breaks a flowchart; capitalise it or use another
  id.
* In a swimlane, a `direction` set inside a subgraph is ignored once its nodes link to
  nodes outside it; set the direction on the whole flowchart.
* Newer diagram types (`architecture-beta`) may not render in the Mermaid version a wiki
  or Git host embeds; render on the target, or fall back to a flowchart with subgraphs.
* Mermaid lays nodes out itself; when the user needs exact positions, use draw.io.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
