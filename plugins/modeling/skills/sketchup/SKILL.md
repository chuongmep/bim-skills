---
name: sketchup
description: "Models cleanly in SketchUp and LayOut for design, presentation and BIM exchange. Use when the user sets up a SketchUp template or units, cleans a messy or heavy model (loose geometry, tags, purge), chooses groups or components, prepares scenes and styles for LayOut, classifies objects for IFC export, or sends SketchUp to Revit, Archicad or 3ds Max. Not for Revit or Archicad modelling (revit-modeling, archicad), FormIt (formit) or render settings (render-engines)."
license: MIT
compatibility: "Needs SketchUp (LayOut comes with SketchUp Pro)."
---

# SketchUp

## Set-up

* Start from a template with the right **units** (mm or m), with *Enable length snapping*
  and the precision set. Geo-locate the model if it relates to a real site
  (`shared-coordinates`).
* Model at real size, near the origin, with the axes aligned to the main grid.

## The rules that keep a model usable

| Rule | Why |
|---|---|
| All raw geometry stays on **Untagged**. Tags go on groups and components only | Tagged raw edges and faces hide geometry unpredictably |
| Every object is a **group or component**, never loose geometry | Loose geometry sticks to other objects |
| Use **components** for anything repeated (windows, furniture) | Editing one edits all of them, and the file stays light |
| Name components and groups, nest them logically (building › level › element) | You can find objects in the Outliner, and they export with structure |
| Keep front faces (white) outward, and fix reversed faces | Rendering, export and 3D printing depend on face orientation |
| Purge unused components, materials and styles before sharing | File size and speed |
| Use proxies or low-poly entourage, and load high-poly assets late | Viewport speed |

## Scenes, styles and LayOut

* **Scenes:** save only what each scene needs (camera, visible tags, style, section
  planes), with names that match the drawing list.
* **Styles:** keep one style per drawing type (for example `Plan-Mono`, `Presentation`),
  and do not edit a style while it is in use without updating it.
* **LayOut:** reference the model's scenes in viewports at standard scales. Update the
  model reference when the model changes. Title blocks come from a LayOut template.

## BIM exchange

* **Classify** groups and components (*Classifier*, with the IFC classification
  loaded), so they export as IfcWall, IfcSlab and so on, not as proxies. Fill in the IFC
  property sets the project needs.
* **Export IFC** (SketchUp Pro): IFC4 (default) or IFC2x3, no IFC 4.3. In SketchUp 2025 and
  older, IFC2x3 export is Windows only (macOS writes IFC4); SketchUp 2026 offers both on
  both (last verified: 2026-12-17, help.sketchup.com). Only classified groups and
  components carry an IFC class; materials and tags are reported to export as
  presentation only, not as `IfcMaterialLayerSet` (unverified). Check the result with
  `model-health-check` and, when the project has an IDS, `ids-validation` (coordination
  plugin).
* For other tools, use DWG/DXF (2D or 3D), FBX/OBJ for visualisation, and
  `.skp` import in Revit, Archicad, Rhino and 3ds Max.

## Clean a received model

Do these steps in order:

1. Purge (*Window > Model Info > Statistics > Purge Unused*).
2. Fix units, scale and position.
3. Group the loose geometry.
4. Move the raw geometry to Untagged.
5. Reverse the reversed faces.
6. Remove hidden and duplicated geometry.
7. Rename the tags to your standard.

## Units

* SketchUp stores inches internally; *Model Info > Units* only sets display. Ruby scripts
  and some exporters see inches, so set the export unit explicitly in DWG, FBX and IFC
  exports.
* General unit checks: `cad-interop`.

## Pitfalls

* **Tagged raw geometry:** edges and faces on a tag hide unpredictably; keep them on Untagged.
* **Loose geometry** sticks to everything it touches; group or make a component first.
* **Unclassified objects** export as `IfcBuildingElementProxy`; classify before IFC export.
* **Far from the origin:** imported CAD or survey data at real coordinates makes the camera
  clip and edges jitter; keep the model near the origin and record the offset.
* **Exploded components** lose instancing and grow the file; edit the definition instead.
* **Small faces that will not form:** SketchUp merges vertices closer than a tiny
  tolerance (about 0.001 inch per community reports; not in official help) and does not
  create very small faces. Model fine details in a copy scaled ×100, then scale back.

## Limits

* No parametric building elements: walls and slabs are faces in groups, so IFC data is
  only what the Classifier adds.
* No IFC 4.3, and IFC export needs SketchUp Pro.
* Single-user files; Trimble Connect shares files, not simultaneous editing.
* Very large or survey-coordinate models clip and jitter; keep near the origin.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
