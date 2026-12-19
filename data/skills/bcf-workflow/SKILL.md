---
name: bcf-workflow
description: "Creates, reads and converts BCF (BIM Collaboration Format, .bcf/.bcfzip) issue files - turning clash or QA results into BCF topics with viewpoints and element selections, listing topics, statuses and comments from a BCF someone sent, and converting BCF back to JSON for tracking. Use when the user mentions BCF, issues to send to a designer, BIMcollab, Revizto, Solibri, Navisworks or ACC issue exchange, or wants to track issue status across coordination rounds. Not for grouping or assigning clashes (clash-triage) or keeping the meeting tracker (coordination-meeting)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# BCF workflow

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

BCF carries *issues*, not models: a topic (title, status, priority, assignee,
description), viewpoints (camera + selected IFC GlobalIds) and comments. Every coordination
tool imports BCF 2.1; BCF 3.0 is supported by fewer tools.

## The script

```bash
# issues JSON (from clash, QA/QC or hand-written) -> BCF 2.1
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bcf-workflow/scripts/bcf_tool.py from-issues triaged.json -o round-03.bcf --project P001 --author coordinator@example.com

# what is in a BCF someone sent?
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bcf-workflow/scripts/bcf_tool.py list returned.bcf
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bcf-workflow/scripts/bcf_tool.py list returned.bcf --format json

# BCF -> issues JSON (to diff rounds, build reports, feed the qaqc-report skill)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bcf-workflow/scripts/bcf_tool.py to-issues returned.bcf -o returned.json

# before sending: structure, required fields, and the receiving project's value lists
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bcf-workflow/scripts/bcf_tool.py validate round-03.bcf --extensions their-extensions.xsd
```

`validate` exits 1 on problems: missing `bcf.version`, topic folder not named after its GUID,
topic without `Title`/`CreationDate`/`CreationAuthor`, comment without `Date`/`Author`/text,
missing viewpoint file, and (with `--extensions`, BCF 2.1 `extensions.xsd` or 3.0
`extensions.xml`) `TopicType`, `TopicStatus`, `Priority` or labels outside the project's
lists. It is written from the BCF schemas but does not run the official XSD.

No dependencies: the script only uses the Python standard library.

Input format: the shared issues JSON described in the repository's `docs/conventions.md`
(`schema: bim-skills/issues@1`; anything else exits 2). Minimum per issue: `title`. `id` is
optional and used for the `[id]` description prefix and as the topic GUID fallback when
`data.key` is absent; without either, the topic gets a random GUID (with a warning).
Recommended: `data.key`, `description`, `category`, `severity`, `status`,
`elements[].guid`, `location` (metres, `[x, y, z]`), `assigned_to`, `labels`. Malformed
optional fields (non-list `labels`, elements without a `guid`, a `location` that is not
three numbers) are rejected with exit 2 instead of a traceback.

What the script writes, per issue:

| Issue field | BCF |
|---|---|
| `data.key` (+ `--project`) | Topic GUID = UUID5 of project and key, and a `key: ...` line at the end of the description, so the next round updates the same topic and `to-issues` recovers the key. `clash-detection`, `clash-triage`, the QA/QC checks, `model-diff` and `qaqc-report` write a stable `key` |
| `id` | `[id]` at the start of the description; the topic GUID only when `data.key` is missing (see Pitfalls) |
| `title` | `Title` (max 255 chars) |
| `status` open / in-progress / resolved / closed | `TopicStatus` Open / In Progress / Resolved / Closed |
| `severity` critical / major / minor / info | `Priority` Critical / Major / Minor / Normal |
| `category` | `TopicType` (`clash` -> Clash, `other` -> Comment, the rest -> Issue) and a label |
| `labels` | `Labels` |
| `elements[].guid` | viewpoint `Selection` components |
| `location` | perspective camera 6.4 m away looking at the point; `to-issues` recovers it from the camera |
| `data.comments` (`[{author, date, text}]`, as `to-issues` writes them) | `Comment` entries, GUIDs derived from their content, so a returned BCF keeps its discussion when you write it again |
| `models` (document level) | `Header/File` entries |

Unknown `status`, `severity` or `category` values are written as Open, Normal and Issue,
with one warning per issue on stderr: fix them in the JSON rather than letting them pass.
## Coordination round routine

1. Run checks (`clash-detection`, `ids-validation --issues`, `model-health-check`,
   `naming-convention-check`, `parameter-completeness`) and produce issues JSON; all of
   them write `data.key`. To send one BCF for the whole round, merge them first with
   `qaqc-report --merged` (it keeps the keys and drops findings two checks share).
2. Triage and assign: remove false positives, set `assigned_to` and `severity` (see the
   `clash-triage` skill).
3. `from-issues` and send the `.bcf` with the models it refers to. Name it with the
   project's ISO 19650 container naming, for example `PRJ-ABC-ZZ-ZZ-CO-X-0003.bcf`.
4. When it comes back, `to-issues` and compare by `data.key`: closed, still open, new comments.
5. Keep one BCF per round as the audit trail.

`to-issues` restores id, key, status, priority, labels, assignee, element GUIDs and the
location.

## Interoperability notes

* In BCF 2.1, `TopicType`, `TopicStatus`, `Priority` and labels are project extensions
  (`extensions.xsd`; BCF 3.0 uses `extensions.xml`). BIMcollab, Revizto and ACC map or
  reject values outside the receiving project's list. Get their extensions file before the
  first round, check with `validate --extensions`, and edit the maps at the top of the
  script if the vocabularies differ. Agree them in the BEP.
* When you re-send an updated topic, set `ModifiedDate` and `ModifiedAuthor`; some
  importers keep their own copy when the date did not change (unverified per tool: test one
  topic). This script writes only creation data.
* Revit BCF add-ins can select elements by `AuthoringToolId` (the Revit ElementId) and
  `OriginatingSystem` on each `Component` when IFC GUIDs were not stored back in Revit. This
  script writes only `IfcGuid`; add the others with `bcf-client` if your recipients need them.
* Snapshots are optional. If you need them, add `snapshot.png` to each topic folder and
  a `<Snapshot>` element next to `<Viewpoint>` in the markup.
* For full read/write of BCF 2.1 and 3.0 including the BCF API (OpenCDE), use the
  `bcf-client` package from IfcOpenShell (0.9.0 on PyPI, released with IfcOpenShell 0.9;
  last verified: 2026-12-17). Pin it with the IfcOpenShell version you use.

## Units

* BCF viewpoint camera positions are in metres in the IFC world coordinate system. Models
  federated on shared coordinates far from the origin can open the camera kilometres away
  in tools that rebase coordinates; when a viewer jumps to an empty place, check the
  model's units and coordinate base. Navisworks clash points
  can be in a different base than the IFC (see `navisworks-clash`).

## Pitfalls

* Issues without `data.key` get the topic GUID from `source:id` (with a warning), or a
  random GUID when they also have no `id`. Ids such as `CL-0001` are renumbered every run,
  so round 2 can overwrite an unrelated round-1 topic. Export only issues that carry
  `data.key`.
* A different `--project` code gives every topic a new GUID: pass the same code every
  round, or the returned BCF no longer matches.
* Viewpoints without a camera still select elements, but some viewers then open at the
  default view. Pass `location` whenever you have it.
* Autodesk Construction Cloud (ACC) Issues, now being brought under the Forma industry
  cloud brand while ACC products continue, maps BCF fields its own way: import one test
  topic before sending hundreds.

## Limits

* Writes BCF 2.1 only (reads 2.1 and 3.0). No snapshots, clipping planes, colouring or
  visibility exceptions in viewpoints, and no `ModifiedDate`/`ModifiedAuthor`.
* Files only: no BCF API (OpenCDE) to a server; use `bcf-client` or the platform's API.
* `to-issues` cannot restore `ifc_class`, `name` or `model` (BCF stores GUIDs only; join
  them back from the models with `ifc`), and the
  location it recovers is exact only for viewpoints this script wrote.
