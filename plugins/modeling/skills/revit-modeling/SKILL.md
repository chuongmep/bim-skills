---
name: revit-modeling
description: "Sets up and models Revit projects correctly - project template, levels and grids, copy/monitor between disciplines, linking (RVT, CAD, IFC) instead of importing, worksharing and worksets, phases and design options, and modelling rules for architecture, structure and MEP so the model schedules, coordinates and exports cleanly. Use when the user starts a Revit project, sets up worksharing or links, asks how to model an element type correctly, or fixes a model that schedules or exports badly. Not for families (revit-families), sheets and views (revit-documentation), model clean-up (revit-model-health), template content (template-setup) or API code (revit-api)."
license: MIT
compatibility: "Needs Autodesk Revit."
---

# Revit modelling

## Project setup (in this order)

1. **Template:** start from the organisation's template (`.rte`, see `template-setup`),
   never a blank project or someone else's model.
2. **Coordinates:** set the survey point, project base point and true north before you
   model anything (see `shared-coordinates`). Link the coordination marker model
   (`shared-coordinates` section 2) and confirm it lands on the markers before modelling.
3. **Levels and grids:** one discipline owns them, usually architecture. Others use
   **Copy/Monitor** so that changes are reported. Use names from the project naming
   standard, and keep levels to real floors and key structural planes.
4. **Links:** link other disciplines' models (Origin to Origin or By Shared Coordinates)
   and pin them. Link CAD files with *Current view only* when they are references.
   **Never import** CAD into a project model.
5. **Worksharing:** create the central model on a server, or in the cloud with Revit
   Cloud Worksharing (Autodesk Docs, BIM Collaborate Pro), and work in local copies.

## Worksharing rules

* Worksets: one per discipline, building zone or major system (for example
  `ARC-Shell`, `ARC-Interior`, `LINK-STR`, `GRID-LEVEL`). Put each link on its own
  workset, so users can close that workset when they open the model. For a single
  link, *Manage Links > Unload for me* also unloads it for the current user only.
* Before you sync, relinquish everything you do not need. Sync often (about every
  hour) and always before you close.
* If someone else owns an element, request it. Never detach and overwrite the central
  model to get round ownership.
* **Upgrading to a new Revit year:** the whole team and every linked model move together.
  Upgrade the template first (`template-setup`), then each linked model, then the host.
  For a workshared model: everyone syncs and closes, open the central with *Detach and
  preserve worksets*, save it as the new central (or upgrade it in the cloud), and everyone makes new local
  copies. Check warnings and links after the upgrade (`revit-model-health`).

## Phases and design options

* **Phases:** use them for renovation (Existing, Demolition, New construction). Set the
  phase and phase filter on each view. Do not use phases for construction sequencing;
  use 4D tools for that.
* **Design options:** use them for alternatives that are still open. Before the final
  model issue (IFC, handover), *Accept Primary* and delete the secondary options, unless
  the BEP asks for options to be issued. Options left in the model skew schedules and
  clash results.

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

* Linking DWG: set *Import units* explicitly instead of *Auto-Detect*.
* Project units: `template-setup`; internal units in code: `revit-api`; unit checks
  after an exchange: `cad-interop`.

## Before sharing the model

1. Purge, review warnings, check that links resolve (`revit-model-health`).
2. Close design options that are not needed, and set the views and phases to their
   default states.
3. Export to IFC with the project's saved setup (Coordinate Base, mapping: `ifc`,
   references/export-mapping.md), then check the IFC with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Pitfalls

* **Imported CAD:** an import cannot be reloaded and fills the project with line patterns
  and layers; link instead.
* **Detaching to get round ownership** overwrites the team's work; request the element.
* **Unconnected wall heights** do not follow level changes; constrain the top to a level.
* **Phases as a construction sequence:** phases are for renovation states; use 4D tools.
* **Design options left in** at issue skew schedules and clash results.
* **Upgrading out of order:** a link in an older Revit year is upgraded in memory on every
  open, which slows the model; upgrade the template, then the links, then the host.
