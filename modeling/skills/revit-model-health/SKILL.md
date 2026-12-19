---
name: revit-model-health
description: "Audits, scores and cleans Revit models, with a script that summarises the warnings HTML export. Use when a Revit model is slow, large, crashes or syncs badly, before a milestone or handover, when the user asks for a Revit model audit, compares warnings before and after a clean-up, finds imported CAD or in-place families, or maintains the central model (audit, compact, purge). Not for IFC model checks (model-health-check), modelling rules (revit-modeling) or template content (template-setup)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Audit steps need Autodesk Revit; the script reads exported warnings without it."
---

# Revit model health

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Measure

| Metric | Where to get it | Why it matters |
|---|---|---|
| Open time, sync-with-central time, central file size | Revit journal files (`%LOCALAPPDATA%\Autodesk\Revit\Autodesk Revit 20xx\Journals`, time stamps around open and sync) or the Worksharing Monitor; record them at every milestone | The numbers users feel. A model is "slow" only against these, measured the same way each time |
| Warnings, by type | *Manage > Warnings > Export* (HTML), then `warnings_summary.py` | Duplicates, overlaps and joins slow the model and hide errors |
| File size and its growth per week | The central file on disk or in ACC | Sudden growth points to imports, images or groups |
| Imported CAD (not linked) | *Manage > Object Styles > Imported Objects* tab (imported and linked CAD); tell imports from links with the API (`ImportInstance.IsLinked`) or *Insert > Manage Links > CAD Formats* (whether imports are listed there: unverified per version) | Heavy, and it pollutes line patterns and layers |
| In-place families | A schedule or the API | Hard to manage, regenerate slowly |
| Model groups, and how often each is used | *Project Browser > Groups* | Large nested groups slow every edit |
| Views not on sheets | A view list schedule | They are opened and regenerated for no use |
| Purgeable families and types | *Purge Unused* (count before purging) | Bigger file, longer load |
| Design options and phases still in use | *Manage > Design Options* | Skewed schedules and clashes |
| Links: loaded, unloaded, not found | *Manage Links* | Broken references and coordination gaps |
| Worksets and who owns them | *Worksets* dialog | Blocked edits and slow syncs |
| Rooms not placed, not enclosed or redundant | A room schedule (Area, Perimeter) and the warnings | Wrong areas and room data |
| Families loaded vs placed | *Purge Unused* preview, or a family schedule | Load time and file size |
| Duplicate *Mark* values | A schedule sorted by Mark, or the "Elements have duplicate Mark values" warning | Tags and schedules point at the wrong element |

With a Revit MCP server or an add-in, collect these with the API in one pass. The rules
are in `revit-api` (programming plugin).

## 2. Score and prioritise

Report each metric with its value, the project's threshold, and a status
(OK / watch / fix). Thresholds depend on model size and the team, so agree them in the
BEP. Indicative values and the score formula are in
[references/thresholds.md](references/thresholds.md). Summarise the warnings export with:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/revit-model-health/scripts/warnings_summary.py "Model_Error Report.html" --elements 48000 --max-per-1000 20
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/revit-model-health/scripts/warnings_summary.py after.html --baseline before.html
```

It counts warnings by message, rates each message (below), lists the top 20 with their
element ids, works out warnings per 1000 elements, and with `--baseline` shows what was
fixed and what is new. Exit code 1 means a finding:

* `over-threshold`: above `--max-warnings` or `--max-per-1000` (needs `--elements`, the
  model's element count, which the export does not hold). With no threshold and no
  baseline, **every warning is a finding**: pass a threshold to use it as a gate.
* `increase`: the total went up against `--baseline`.
* `new-type` / `type-increase`: a message that is new, or occurs more often, even when the
  total stayed the same (a clean-up in one place can hide a regression in another).
  `--totals-only` turns these off.

`--format issues` writes bim-skills issues@1 (one issue per warning row, `category:
model-health`, stable `data.key` from message and element ids) for `qaqc-report` or
`bcf-workflow`. It finds the table by its *Error message* header; for a localized Revit
pass the header text of its export with `--header-text`. If no header matches, it stops
with an error instead of guessing.

**Not all warnings cost the same.** The script rates these major by default, because they
distort quantities, rooms and tags; most join and attach warnings are cosmetic (minor):

| Warning (message starts with) | Effect |
|---|---|
| *There are identical instances in the same place* | Double counts in schedules and quantities |
| *Highlighted walls overlap* | Wrong room boundaries and areas, double wall quantities |
| *Room is not in a properly enclosed region* | Room has no area; room data and schedules are wrong |
| *Multiple Rooms are in the same enclosed region* | All but one room are redundant and report no area of their own |
| *Elements have duplicate "Mark" values* | Tags and schedules point at the wrong element |

Override or extend the ratings with `--severity-map rules.json`
(`{"message substring": "critical|major|minor|info"}`).

Typical priorities:

1. **Crash or sync failures:** corrupt elements (try *Audit* on open), and central
   model problems.
2. **Imported CAD, duplicate or overlapping elements, very large groups.**
3. **Warnings of the same type in large numbers:** fix by type, not one at a time.
4. Unused views, families, types and materials.

## 3. Fix safely

* Work on a **detached copy** first and compare. Then fix the live model with the
  team informed, and everyone synced and out of the model when it is needed.
* **Purge** only after you check that the content is not needed later (template
  families). Repeat it until the count is 0, because nested content becomes purgeable.
* **Imported CAD:** delete it and link the CAD file instead, or rebuild it as Revit
  elements.
* **Warnings:** remove duplicate instances, fix wall and room overlaps, and join or
  unjoin by rule.
* **Central model:** open it with *Audit*, then save with *Compact* periodically.
  Create new local copies afterwards. *Compact* only rewrites the file to reclaim free
  space; it removes no content. A central that keeps growing after purging usually holds
  raster images, CAD imported inside families, or copies of large nested groups.

## 4. Report

Report:

* the date, the model and its version;
* the metric table with status;
* the top fixes with their owner;
* the before and after values for the fixes done.

Keep the results to show the trend from one milestone to the next.

## Units

* Look for imported CAD with wrong units (huge extents, tiny or kilometre-sized
  geometry). Unit checks: `cad-interop`.

## Pitfalls

* **Purging too much:** *Purge Unused* also removes template families and types the
  project needs later; check the list before purging.
* **Old local copies** after an audit and compact of the central model keep old data; make
  new locals.
* **Indicative thresholds as rules:** the values in references/thresholds.md are a
  starting point; agree the project's own in the BEP.
* **Comparing totals only:** the same total can hide a new, worse warning type; keep the
  default per-type comparison.
* **Judging speed by feel:** without journal times from the same machine and network,
  "faster after clean-up" is not evidence.

## Limits

* The warnings export holds message and element ids only: no category, level, workset or
  owner. Elements in linked models are not listed with their own ids.
* The export has no element count, so warnings per 1000 elements needs `--elements` from
  a schedule or the API.
* The script reads the HTML export only; it cannot see the model, run *Audit* or tell
  why a warning exists. Severity is by message text, not by impact on this model.
* Message texts change between Revit versions and languages; a baseline from another
  version or language shows every message as new.
* Open and sync times depend on hardware, network and the number of users on the
  central; compare them only under the same conditions.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
