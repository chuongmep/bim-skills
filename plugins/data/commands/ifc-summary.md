---
description: "Summarise an IFC model - schema, units, storeys, element counts, property sets and obvious export problems"
argument-hint: "<path/to/model.ifc>"
---

Summarise the IFC model at `$ARGUMENTS` using the `ifc` skill.

1. Run the skill's `scripts/ifc_summary.py` on the file (with `uv run`).
2. Report in this order, briefly:
   - schema, authoring tool, file size, units (and scale to metres), georeferencing;
   - spatial structure: storeys with elevations and element counts;
   - top element classes and their counts;
   - property sets present (standard `Pset_`/`Qto_` vs tool-specific ones).
3. List the red flags from the `flags` section with their one-line fix (proxies, no `Qto_`
   quantities, orphans, storeys without elements, tool-named property sets, duplicate
   GlobalIds, no georeferencing, IFC2X3). Add any the script cannot see, such as IFC2X3
   when the contract asked for IFC4, and say the flags are hints, not a pass/fail check.
4. Suggest the next useful command (a query, a QA check, a clash run).

If no path was given, ask for one. If the file does not exist, say so and stop.
