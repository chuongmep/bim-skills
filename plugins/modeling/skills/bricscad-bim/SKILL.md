---
name: bricscad-bim
description: "Models buildings in BricsCAD BIM in a DWG-native workflow - set-up for AutoCAD users, direct modelling with 3D solids, BIMIFY automatic classification, manual classification, building materials and compositions, spatial locations (buildings and storeys), spaces, propagating details, generating plans, sections and sheets from the model, property sets and IFC export. Use when the user models or documents a building in BricsCAD BIM, converts massing or AutoCAD solids into a BIM model, or exports BricsCAD to IFC. Not for AutoCAD drafting standards (autocad), Revit (revit-modeling) or IFC checks after export (model-health-check, ids-validation)."
license: MIT
compatibility: "Needs BricsCAD BIM."
---

# BricsCAD BIM

BricsCAD BIM is a DWG-based modeller: walls and slabs are classified 3D solids, not
separate object types. Command names and features differ between versions and
licence levels: `BIMSECTION` and `BIMSECTIONUPDATE` are confirmed in the current command
reference; check the others named below in the reference for your release.

## Set-up for AutoCAD users

* Commands, layers, blocks, xrefs and LISP mostly work as in AutoCAD (`autocad`). Keep
  the office layer and text standards in the template.
* Start from a **BIM template** with units, building materials, compositions and
  property sets already defined.
* Set the origin and the geographic location once (`shared-coordinates`).
* Use the **Structure** panel to see the model by building, storey and type; it
  replaces most layer-based navigation.

## Modelling with solids

* Model with **solids** and direct modelling (push/pull, the Quad cursor and the quick
  drawing tools), with walls, slabs, columns and beams as solids of the right size.
* Use linear solids for beams, columns and profiles from the profile library.
* Insert doors, windows and furniture from the library (parametric blocks).
* Keep solids clean: no overlapping duplicates, joined at the right connections.

## Classification

| Step | Rule |
|---|---|
| **BIMIFY** | Automatically classifies solids (walls, slabs, columns, beams...) and can assign storeys; run after massing or AutoCAD 3D imports |
| Review | Check every element in the Structure panel; fix wrong guesses with manual classification (*BIMCLASSIFY*) |
| Unclassified | Nothing is left unclassified before IFC export |

## Materials and compositions

* **Building materials** carry physical, render and hatch data.
* **Compositions** are layered build-ups (wall and slab types). Attach them to solids
  so the thickness, layers and hatching follow the specification.
* Name compositions like the specification; they become types in IFC and schedules.
* Propagate standard **details** (wall/slab junctions) along the model with
  `BIMPROPAGATE` instead of editing each junction.

## Spatial locations and spaces

* Define **spatial locations** (building, storeys with elevations) with
  `BIMSPATIALLOCATIONS` and assign every element to a storey.
* Create **spaces** from enclosing walls for areas and room data.

## Drawings

* Place **sections** (plans, sections, elevations) in the model with `BIMSECTION` and
  generate or update their drawings with `BIMSECTIONUPDATE`; drawings go to sheet
  layouts and update when the model changes.
* Control graphics through section and drawing styles, not by exploding views.
* Schedules (BIM tables) come from classified elements and properties.

## Data and IFC export

1. Add **property sets** to classified elements, using IFC common sets where possible.
2. Check classification, storey, composition and properties in the Properties panel.
3. Export IFC with `IFCEXPORT` (IFC2x3 or IFC4, as agreed) with the spatial structure and
   georeference.
4. Import received IFC as a reference or as solids depending on whether you must edit.
5. Before sharing, check the file with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Units

* Like AutoCAD, set `INSUNITS` and drawing units in the template; check them before
  inserting blocks or attaching xrefs.
* General unit checks: `cad-interop`.

## Pitfalls

* **Trusting BIMIFY:** it classifies from shape and position, and ambiguous solids
  (upstands, sloped or thin elements) can get the wrong class; review every element in the
  Structure panel and fix it with *BIMCLASSIFY*.
* **No class or no storey:** unclassified solids and solids without a spatial location
  export as proxies or outside the spatial structure.
* **Exploded drawings:** exploding a generated section drawing cuts its link to the model,
  so `BIMSECTIONUPDATE` no longer updates it; change graphics through styles.
* **Duplicate solids** from AutoCAD imports double the quantities and clash with
  themselves; remove overlaps before running BIMIFY.

## Resources

Developer references and SDKs: [references/resources.md](references/resources.md).
