# Discipline modelling rules

## Architecture

* **Walls:** use a separate type for each build-up, with the layers set (core,
  finishes, membranes). Model finish layers as separate walls only when they are built
  or tendered separately.
* **Floors and ceilings:** model them per level and per room or zone, so they schedule
  by area.
* **Doors and windows:** host them in walls. Mark and number them with a scheme
  (level + sequence). Fire ratings go in parameters, not in names.
* **Rooms:** set the name, number, department and finish parameters. Check for room
  separation lines that create unwanted rooms.
* **Curtain walls:** grid by rules, and use panel and mullion types instead of single
  overrides.
* **Stairs and railings:** use the stair tool, with the maximum riser and minimum tread
  depth set in the stair type, so Revit warns when a run breaks them.

## Structure

* Columns and beams are placed level to level. Use **structural** families (structural
  usage and material set), not architectural columns.
* **Analytical model (Revit 2023+):** analytical members and panels are independent
  elements. Revit no longer creates them from the physical model, and they are not
  deleted with it. Create them by hand or with *Analytical Automation* (Dynamo), keep
  them associated with their physical elements, and check nodes, links and supports
  before exporting to analysis software (`structural-analysis-exchange`).
* Use foundations, slabs and walls with structural usage. Model openings with the
  opening tool, or as shafts across levels.
* Rebar: only when the LOD requires it. It increases file size heavily, so use a
  separate model or worksets.

## MEP

* Every element belongs to a **system** (duct, piping, electrical circuit), with the
  system type and classification set. Disconnected parts break flow and sizing.
* Use routing preferences per pipe or duct type. Join with fittings, not overlapping
  segments.
* Model equipment with connectors (flow, pressure, electrical data) that come from the
  manufacturer or the specification.
* Spaces are placed in all conditioned areas (for load calculation), matched to the
  architectural rooms.
* Insulation and lining go in their own tools and types, not inside the segment size.
* Clearance zones for access and maintenance can be modelled as nested
  generic models, so that clash tests can use them.
