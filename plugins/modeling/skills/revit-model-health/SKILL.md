---
name: revit-model-health
description: Audits and cleans Revit models - warnings by type, file size and what drives it, purgeable content, imported CAD, in-place families, groups, unused views and design options, worksets and link status, central model maintenance (audit, compact, detach) - and reports a scored health check with fixes in priority order. Use when a Revit model is slow, large, crashes or syncs badly, before a milestone or handover, or when the user asks for a Revit model audit. Not for IFC model checks (model-health-check in coordination) or for modelling rules (revit-modeling).
---

# Revit model health

## 1. Measure

| Metric | Where to get it | Why it matters |
|---|---|---|
| Warnings, by type | *Manage > Warnings > Export* (HTML) | Duplicates, overlaps and joins slow the model and hide errors |
| File size and its growth per week | The central file on disk or in ACC | Sudden growth points to imports, images or groups |
| Imported CAD (not linked) | *Manage > Object Styles > Imported* categories, or the API | Heavy, and it pollutes line patterns and layers |
| In-place families | A schedule or the API | Hard to manage, regenerate slowly |
| Model groups, and how often each is used | *Project Browser > Groups* | Large nested groups slow every edit |
| Views not on sheets | A view list schedule | They are opened and regenerated for no use |
| Purgeable families and types | *Purge Unused* (count before purging) | Bigger file, longer load |
| Design options and phases still in use | *Manage > Design Options* | Skewed schedules and clashes |
| Links: loaded, unloaded, not found | *Manage Links* | Broken references and coordination gaps |
| Worksets and who owns them | *Worksets* dialog | Blocked edits and slow syncs |

With a Revit MCP server or an add-in, collect these with the API in one pass. The rules
are in `revit-api` (programming plugin).

## 2. Score and prioritise

Report each metric with its value, the project's threshold, and a status
(OK / watch / fix). Thresholds depend on model size and the team, so agree them in the
BEP. Typical priorities:

1. **Crash or sync failures:** corrupt elements (try *Audit* on open), and central
   model problems.
2. **Imported CAD, duplicate or overlapping elements, very large groups.**
3. **Warnings of the same type in large numbers:** fix by type, not one at a time.
4. Unused views, families, types and materials.

## 3. Fix safely

* Work on a **detached copy** first and compare. Then fix the live model with the
  team informed, and everyone synced and out of the model when it is needed.
* **Purge** only after you check that the content is not needed later (template
  families). Run it two or three times, because nested content becomes purgeable.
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

* Check Project Units against the standard, and look for imported CAD with wrong units
  (huge extents, tiny or kilometre-sized geometry).
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
