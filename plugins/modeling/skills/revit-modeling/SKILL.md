---
name: revit-modeling
description: Sets up and models Revit projects correctly - project template, levels and grids, copy/monitor between disciplines, linking (RVT, CAD, IFC) instead of importing, worksharing and worksets, phases and design options, and modelling rules for architecture, structure and MEP so the model schedules, coordinates and exports cleanly. Use when the user starts a Revit project, sets up worksharing or links, asks how to model an element type correctly, or fixes a model that schedules or exports badly. Not for families (revit-families), sheets and views (revit-documentation), model clean-up (revit-model-health) or API code (programming plugin).
---

# Revit modelling

## Project setup (in this order)

1. **Template:** start from the organisation's template (`.rte`), never a blank project
   or someone else's model. The template sets units, view templates, object styles,
   line weights, materials, families and browser organisation.
2. **Coordinates:** set the survey point, project base point and true north before you
   model anything (see `shared-coordinates`).
3. **Levels and grids:** one discipline owns them, usually architecture. Others use
   **Copy/Monitor** so that changes are reported. Use names from the project naming
   standard, and keep levels to real floors and key structural planes.
4. **Links:** link other disciplines' models (Origin to Origin or By Shared Coordinates)
   and pin them. Link CAD files with *Current view only* when they are references.
   **Never import** CAD into a project model.
5. **Worksharing:** create the central model on a server or in the cloud (BIM 360/ACC),
   and work in local copies.

## Worksharing rules

* Worksets: one per discipline, building zone or major system (for example
  `ARC-Shell`, `ARC-Interior`, `LINK-STR`, `GRID-LEVEL`). Put each link on its own
  workset, so a user can unload it for themselves only.
* Before you sync, relinquish everything you do not need. Sync often (about every
  hour) and always before you close.
* If someone else owns an element, request it. Never detach and overwrite the central
  model to get round ownership.

## Phases and design options

* **Phases:** use them for renovation (Existing, Demolition, New construction). Set the
  phase and phase filter on each view. Do not use phases for construction sequencing;
  use 4D tools for that.
* **Design options:** use them for alternatives that are still open. Accept the
  primary option and delete the others before issue. Options left in the model skew
  schedules and clash results.

## Modelling rules

* Model elements **with the right category and type**: a wall as a wall, not as a
  generic model or in-place mass. Use in-place families only for one-off objects.
* Host elements on the correct level, with explicit offsets. Walls run from base level
  to top constraint, not unconnected heights, unless that is intended.
* Rooms and spaces must be bounded and placed once. Areas follow the measurement
  standard the project uses.
* Set the parameters the project requires as you model, not at the end. Use the
  shared parameters from the project file.
* Model to the LOD/LOIN in the BEP: no more detail than required (detail costs
  performance), and no less.

Discipline rules (architecture, structure, MEP) are in
[references/disciplines.md](references/disciplines.md).

## Units

* Project Units (*Manage > Project Units*) come from the template: length, area, volume,
  angle, slope and rounding; check them before modelling.
* The API and Dynamo work in internal units (feet, radians) whatever the display shows
  (`revit-api` covers conversion).
* Linking or importing DWG: set *Import units* explicitly instead of *Auto-Detect*, then
  measure a known dimension.
* General unit checks: `cad-interop`.

## Before sharing the model

1. Purge, review warnings, check that links resolve (`revit-model-health`).
2. Close design options that are not needed, and set the views and phases to their
   default states.
3. Export to IFC with the project mapping (`ifc` in the data plugin), then
   check the IFC with the coordination plugin.
