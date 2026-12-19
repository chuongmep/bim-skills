---
name: revit-modeling
description: "Sets up and models Revit projects so they schedule, coordinate and export cleanly. Use when the user starts a Revit project (levels, grids, links, Copy/Monitor), sets up worksharing or worksets, hits element ownership problems, upgrades a workshared project to a new Revit year, uses phases or design options, or asks how to model architecture, structure or MEP elements correctly. Not for families (revit-families), sheets and views (revit-documentation), model clean-up (revit-model-health), template content (template-setup) or API code (revit-api)."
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
   **Copy/Monitor** so that changes are reported. Copy/Monitor works on a directly
   loaded link only (not nested links); changes show on open or reload, and someone must
   run *Coordination Review* on purpose. Use names from the project naming standard, and
   keep levels to real floors and key structural planes.
4. **Links:** link other disciplines' models (Origin to Origin or By Shared Coordinates)
   and pin them. Link CAD files with *Current view only* when they are references.
   **Never import** CAD into a project model. To place rooms against a linked
   architecture, tick *Room Bounding* in the link's type properties first; linked walls
   do not bound host rooms otherwise.
5. **Worksharing:** create the central model on a server, or in the cloud with Revit
   Cloud Worksharing (Forma Data Management, formerly Autodesk Docs; BIM Collaborate Pro), and work in local copies.

## Worksharing rules

* Worksets: one per discipline, building zone or major system (for example
  `ARC-Shell`, `ARC-Interior`, `LINK-STR`, `GRID-LEVEL`). Put each link on its own
  workset, so users can close that workset when they open the model. For a single
  link, *Manage Links > Unload for me* also unloads it for the current user only.
* Before you sync, relinquish everything you do not need. Sync often (about every
  hour) and always before you close.
* Ownership is per element. Borrowing (editing an element and getting it on the fly) is
  the normal mode; make a whole workset *Editable* only for set-up work, because it
  blocks the team from every element on it.
* If someone else owns an element, request it. Never detach and overwrite the central
  model to get round ownership.
* **Upgrading to a new Revit year:** the whole team and every linked model move together.
  Upgrade the template first (`template-setup`), then each linked model, then the host.
  For a workshared model: everyone syncs and closes, open the central with *Detach and
  preserve worksets*, save it as the new central (or upgrade it in the cloud), and everyone
  makes new local copies. Check warnings and links after the upgrade (`revit-model-health`).
  Upgrading is one way: a file saved in year N never opens in year N-1. Keep the
  pre-upgrade copy until every party has moved.

## Phases and design options

* **Phases:** use them for renovation (Existing, Demolition, New construction). Set the
  phase and phase filter on each view. Do not use phases for construction sequencing;
  use 4D tools for that. Linked models show the right phase only when *Phase Mapping* in
  the link type maps their phases to the host's.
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

## Project set-up record

Hand the BIM manager a one-page record to sign before modelling starts: template name and
version; Revit version and build; survey point and project base point values and how the
coordinates were acquired (`shared-coordinates`); levels and grids owner and pinned
status; link list (file, positioning, workset, pinned); workset list; phases and design
options in use. With a Revit MCP server or add-in, read these through the API
(`revit-api`) instead of by hand.

## Before sharing the model

1. Purge, review warnings, check that links resolve (`revit-model-health`).
2. Close design options that are not needed, and set the views and phases to their
   default states.
3. Export to IFC with the project's saved setup (Coordinate Base, mapping: `ifc`,
   references/export-mapping.md), then check the IFC with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Pitfalls

| Symptom | Usual cause |
|---|---|
| Hundreds of odd line patterns and layers appear | CAD imported instead of linked |
| A teammate's work vanished after a sync | Someone detached and saved over the central to get round ownership |
| Walls stop short or poke through after a level moves | Unconnected heights instead of a top constraint |
| Schedules count twice, clashes on phantom elements | Secondary design options left in at issue |
| Opening the host is slow every time | A link is in an older Revit year and upgrades in memory on each open |
| Rooms ignore linked walls | *Room Bounding* not ticked on the link type |
| Linked elements missing in a renovation view | Phases of the link not mapped (*Phase Mapping*) |

## Limits

* Two people can never edit the same element at once; ownership is per element.
* A link cannot be edited in place; open its own model.
* Copy/Monitor does not reach nested links and reports changes, it does not apply them.
* Upgrades are one way; no Revit saves back to an older year.
* Phases do not carry through links without phase mapping.
