---
name: allplan
description: "Models and documents buildings and reinforced concrete in Nemetschek Allplan. Use when the user sets up an Allplan project or building structure, models walls, precast or rebar with bending schedules, maps attributes and IFC object types for export, automates with PythonParts or Visual Scripting, or shares a model through Bimplus with BCF issues. Not for Tekla detailing (tekla-structures), Archicad (archicad) or IFC checks after export (model-health-check, ids-validation)."
license: MIT
compatibility: "Needs Nemetschek Allplan."
---

# Allplan

Allplan is used heavily for concrete and reinforcement as well as architecture. Yearly
releases: Allplan 2026 (with 2026-1) is documented here. Allplan 2027 was scheduled
for 28 October 2026, next to Allplan Max 2027 (trade press); its IFC formats are unverified
(last verified: 2026-12-19). Menu names vary by version
and region.

## Project structure

* Create projects from the **office standard** (project template): pens, line types,
  layers, attributes, surface styles and IFC mapping come from it. Use *Project
  standard* only where the office says so.
* **Building structure:** Project > Site > Building > Storey > drawing files.
  Every element belongs to a drawing file under the right storey, so IFC export and
  quantities find it.
* **Drawing files:** split by storey and discipline (for example walls, slabs,
  reinforcement, annotation). Keep reinforcement in its own drawing files linked to
  the concrete files.
* **Plane model / plane manager:** set storey top and bottom planes first. Walls,
  columns and slabs attach to planes, so a storey height change updates them.
* **Layers** control visibility and print sets; use layer print sets per drawing type.
* Set the **project origin / georeferencing** once (`shared-coordinates`).

## Modelling

| Element | Rule |
|---|---|
| Walls, columns, slabs, beams | Architectural components with material and layer build-up; attach to planes |
| Openings, doors, windows | Use the opening tools and SmartParts / library parts, not boolean cuts |
| Stairs, roofs | Dedicated tools; check heights against the planes |
| General 3D / free solids | Only when no component fits; assign the IFC object type |
| Precast | Precast elements and connections per the precast workflow (check licence) |

* Check **associative views** (sections, elevations) update with the model.

## Reinforcement

* Model reinforcement in 3D (bar shapes, placements, meshes) in associative sections
  of the concrete; do not draw 2D bars that schedules cannot see.
* Follow the code settings (cover, bending radii, bar diameters) from the office
  standard; set concrete cover on the component.
* Number marks consistently and generate **bending schedules** and bar lists from the
  model; re-check after any concrete change. Decide once whether bar marks count per
  drawing file or per project (set in the options); mixing the two scopes duplicates
  marks (option names per release unverified).
* Clash-check rebar against embeds and openings in 3D before issue.

## Attributes

* Use the **attribute favourites** / sets from the standard, not free-typed text.
* Set the **IFC object type** (entity) and predefined type on each element.
* User-defined attributes map to IFC property sets through the export mapping.

## IFC export

1. Choose the IFC version: Allplan 2026 exports IFC2x3, IFC4 (also IFC4PRECAST) and
   IFC 4.3, which first came with Allplan 2022 for infrastructure (last verified:
   2026-12-17, Allplan 2026 data exchange formats). For IFC4, *Reference View* for
   coordination or *Design Transfer View* only when the receiver edits geometry.
2. Use the office attribute mapping file (Allplan attributes to `Pset_*` properties) and
   the export theme for the receiver's purpose (coordination, quantities, handover).
   General mapping rules: `ifc`, references/export-mapping.md.
3. Export from the building structure (selected storeys), not from loose drawing files.
4. Include georeferencing and base quantities as agreed.
5. Before sharing, check the file with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Automation

* **PythonParts** (Allplan Python API): parametric objects and scripted tools; start from
  the official examples for your release (references/resources.md).
* **Visual Scripting:** node-based scripts for parametric objects and repeated tasks,
  without code.
* **Bimplus API:** REST access to Bimplus projects, models, attributes and issues for
  reports and integrations.

## Bimplus collaboration

* **Bimplus** is Allplan's cloud openBIM platform: upload IFC and native models,
  combine disciplines, manage attributes and run model comparisons.
* Track issues in Bimplus (BCF-compatible), link them to elements, and sync them back
  to Allplan to resolve.
* For simultaneous editing of one Allplan project, use the office's multi-user /
  Allplan Share set-up (check licence), not copied project folders.

## Units

* Check the length and angle units in the options and in the IFC export settings; they
  can differ. Unit checks: `cad-interop`.

## Pitfalls

* **Outside the building structure:** a drawing file not assigned to a storey is left out
  of the IFC export and the storey quantities; check the structure before every export.
* **No IFC object type:** Allplan then guesses from the tool, so general 3D solids land as
  `IfcBuildingElementProxy`. Set the type and predefined type on each element.
* **Boolean openings:** openings cut with booleans or free solids export as plain
  geometry, not as openings, doors and windows; use the opening tools and SmartParts.
* **Stale reinforcement:** 2D-drawn bars never reach the bending schedules, and marks lag
  behind a concrete change; renumber and regenerate the schedules before every issue.

## Limits

* Elements outside the building structure are invisible to IFC export and storey
  quantities.
* Bimplus coordinates IFC models, attributes and issues; geometry is changed only in
  Allplan, and issue sync needs the Bimplus connection in Allplan.
* Precast, bridge and multi-user (Allplan Share) features depend on the licence; check
  it before planning those workflows.
* PythonParts depend on the API of one release; re-test them after each upgrade.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
