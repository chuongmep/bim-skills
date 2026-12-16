---
name: allplan
description: Models and documents in Nemetschek Allplan - project set-up and office standards, the building structure and drawing files, plane model (storey planes), layers, architectural components, reinforcement modelling (bar and mesh placement, bending schedules) and precast, attributes and IFC object types, IFC export with mapping, and collaboration in Bimplus with issues and BCF. Use when the user sets up an Allplan project, models architecture or reinforced concrete in Allplan, maps attributes for IFC, or shares an Allplan model through Bimplus. Not for Tekla detailing (tekla-structures), Archicad (archicad) or IFC checks after export (data and coordination plugins).
---

# Allplan

Allplan is used heavily for concrete and reinforcement as well as architecture. Menu
and feature names vary by version and region - check the current version.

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
  model; re-check after any concrete change.
* Clash-check rebar against embeds and openings in 3D before issue.

## Attributes

* Use the **attribute favourites** / sets from the standard, not free-typed text.
* Set the **IFC object type** (entity) and predefined type on each element; Allplan
  guesses from the tool otherwise.
* User-defined attributes map to IFC property sets through the export mapping.

## IFC export

1. Choose the IFC version (IFC2x3 or IFC4) and the export theme/mapping for the
   receiver's purpose (coordination, quantities, handover).
2. Export from the building structure (selected storeys), not from loose drawing files.
3. Include georeferencing and base quantities as agreed.
4. Check the file with the data and coordination plugins before sharing.

## Bimplus collaboration

* **Bimplus** is Allplan's cloud openBIM platform: upload IFC and native models,
  combine disciplines, manage attributes and run model comparisons.
* Track issues in Bimplus (BCF-compatible), link them to elements, and sync them back
  to Allplan to resolve.
* For simultaneous editing of one Allplan project, use the office's multi-user /
  Allplan Share set-up (check licence), not copied project folders.

## Units

* Check the length and angle units in the options and in the IFC export settings; verify a
  known dimension after export.
* General unit checks: `cad-interop`.
