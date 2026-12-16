---
description: Summarise an IFC model - schema, units, storeys, element counts, property sets and obvious export problems
argument-hint: <path/to/model.ifc>
---

Summarise the IFC model at `$ARGUMENTS` using the `ifc-query` skill.

1. Run the skill's `scripts/ifc_summary.py` on the file (with `uv run`).
2. Report in this order, briefly:
   - schema, authoring tool, file size, units (and scale to metres), georeferencing;
   - spatial structure: storeys with elevations and element counts;
   - top element classes and their counts;
   - property sets present (standard `Pset_`/`Qto_` vs tool-specific ones).
3. List red flags with a one-line fix each, for example: proxies
   (`IfcBuildingElementProxy`), no `Qto_` quantities, tool-named property sets, elements
   on reference levels, no georeferencing, IFC2X3 when IFC4 was required.
4. Suggest the next useful command (a query, a QA check, a clash run).

If no path was given, ask for one. If the file does not exist, say so and stop.
