---
name: bcf-workflow
description: Creates, reads and converts BCF (BIM Collaboration Format, .bcf/.bcfzip) issue files - turning clash or QA results into BCF topics with viewpoints and element selections, listing topics, statuses and comments from a BCF someone sent, and converting BCF back to JSON for tracking. Use when the user mentions BCF, issues to send to a designer, BIMcollab, Revizto, Solibri, Navisworks or ACC issue exchange, or wants to track issue status across coordination rounds.
---

# BCF workflow

BCF carries *issues*, not models: a topic (title, status, priority, assignee,
description), viewpoints (camera + selected IFC GlobalIds) and comments. Every coordination
tool imports BCF 2.1; BCF 3.0 is supported by fewer tools.

## The script

```bash
# issues JSON (from clash, QA/QC or hand-written) -> BCF 2.1
uv run scripts/bcf_tool.py from-issues issues.json -o round-03.bcf --author coordinator@example.com

# what is in a BCF someone sent?
uv run scripts/bcf_tool.py list returned.bcf
uv run scripts/bcf_tool.py list returned.bcf --format json

# BCF -> issues JSON (to diff rounds, build reports, feed the qaqc-report skill)
uv run scripts/bcf_tool.py to-issues returned.bcf -o returned.json
```

No dependencies: the script only uses the Python standard library.

Input format: the shared issues JSON described in the repository's `docs/conventions.md`
(`schema: bim-skills/issues@1`). Minimum per issue: `id`, `title`. Recommended:
`description`, `category`, `severity`, `status`, `elements[].guid`, `location`
(metres, world coordinates), `assigned_to`, `labels`.

What the script writes, per issue:

| Issue field | BCF |
|---|---|
| `id` | Stable topic GUID (UUID5 of the id), and `[id]` at the start of the description, so re-exports update the same topic and `to-issues` recovers the id |
| `title` | `Title` (max 255 chars) |
| `status` open / in-progress / resolved / closed | `TopicStatus` Open / In Progress / Resolved / Closed |
| `severity` critical / major / minor / info | `Priority` Critical / Major / Minor / Normal |
| `category` | `TopicType` (Clash or Issue) and a label |
| `labels` | `Labels` |
| `elements[].guid` | viewpoint `Selection` components |
| `location` | perspective camera 6 m away looking at the point |
| `models` (document level) | `Header/File` entries |

## Coordination round routine

1. Run checks (`clash-detection`, `ids-validation`, `model-health-check`) and produce issues JSON.
2. Triage and assign: remove false positives, set `assigned_to` and `severity` (see the
   `clash-triage` skill).
3. `from-issues` and send the `.bcf` with the models it refers to. Name it with the
   project's ISO 19650 container naming, for example `PRJ-ABC-ZZ-ZZ-CO-X-0003.bcf`.
4. When it comes back, `to-issues` and compare: closed, still open, new comments.
5. Keep one BCF per round as the audit trail. Do not reuse topic GUIDs for different problems.

## Interoperability notes

* Status and priority vocabularies are project settings in most platforms (BIMcollab,
  Revizto, ACC). Agree them in the BEP; edit the maps at the top of the script if they differ.
* Viewpoints without a camera still select elements, but some viewers then open at the
  default view. Always pass `location` when you have it.
* Snapshots are optional. If you need them, add `snapshot.png` to each topic folder and
  a `<Snapshot>` element next to `<Viewpoint>` in the markup.
* Autodesk Construction Cloud imports BCF into Issues but maps fields its own way;
  check a test topic before sending hundreds.
* For full read/write of BCF 2.1 and 3.0 including the BCF API (OpenCDE), use the
  `bcf-client` package from IfcOpenShell (`pip install bcf-client`).

## Units

* BCF viewpoint camera positions are in metres in project coordinates; when a viewer jumps
  to an empty place, check the model's units and coordinate base.
* General unit checks: `cad-interop`.
