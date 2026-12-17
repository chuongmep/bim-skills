---
name: revit-model-health
description: "Audits and cleans Revit models - warnings by type, file size and what drives it, purgeable content, imported CAD, in-place families, groups, unused views and design options, worksets and link status, rooms, duplicate marks, central model maintenance (audit, compact, detach) - and reports a scored health check (indicative thresholds, a score formula and a script that summarises the Revit warnings HTML export) with fixes in priority order. Use when a Revit model is slow, large, crashes or syncs badly, before a milestone or handover, when the user asks for a Revit model audit, or has a Revit warnings export to analyse. Not for IFC model checks (model-health-check in coordination), modelling rules (revit-modeling) or template content (template-setup)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Audit steps need Autodesk Revit; the script reads exported warnings without it."
---

# Revit model health

## 1. Measure

| Metric | Where to get it | Why it matters |
|---|---|---|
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
uv run scripts/warnings_summary.py "Model_Error Report.html" --elements 48000 --max-per-1000 20
uv run scripts/warnings_summary.py after.html --baseline before.html
```

It counts warnings by message, lists the top 20 with their element ids, works out warnings
per 1000 elements, and with `--baseline` shows what was fixed and what is new. Exit code 1
means a threshold was exceeded or the count went up. It finds the table by its
*Error message* header; for a localized Revit pass the header text of its export with
`--header-text`. If no header matches, it stops with an error instead of guessing.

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
  Create new local copies afterwards.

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
* **Fixing warnings one at a time:** they come in hundreds of the same type; fix by type.
* **Old local copies** after an audit and compact of the central model keep old data; make
  new locals.
* **Imports that look like links:** Object Styles lists imported and linked CAD together;
  tell them apart with `ImportInstance.IsLinked` or *Manage Links*.
* **Indicative thresholds as rules:** the values in references/thresholds.md are a
  starting point; agree the project's own in the BEP.
* **Localized warnings exports** fail to parse; pass the export's header text with
  `--header-text`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
