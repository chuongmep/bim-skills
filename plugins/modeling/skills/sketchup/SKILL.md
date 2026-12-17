---
name: sketchup
description: "Models cleanly in SketchUp for design, presentation and handover - template and units, groups and components, tags (formerly layers) and folders, scenes and styles, LayOut documents, keeping files light, classification and IFC export for BIM workflows, and common extensions. Use when the user models in SketchUp, prepares a SketchUp model for LayOut, rendering or BIM exchange, or receives a messy SketchUp file. Not for Revit or Archicad modelling (revit-modeling, archicad)."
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
* **Export IFC** (SketchUp Pro; the IFC version depends on the SketchUp version), and
  check the result with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).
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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
