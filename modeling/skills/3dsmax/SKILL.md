---
name: 3dsmax
description: "Prepares Autodesk 3ds Max scenes from Revit, Rhino, SketchUp or CAD models for rendering. Use when the user links or imports a BIM or CAD model into 3ds Max (File Link Manager, FBX, SKP), has a slow or heavy viz scene, wrong units, black faces or missing maps, converts materials, sets up cameras, or readies a scene for V-Ray, Corona or Arnold. Not for render engine settings (render-engines) or BIM authoring (revit-modeling)."
license: MIT
compatibility: "Needs Autodesk 3ds Max (Windows)."
---

# 3ds Max for visualisation

## Scene set-up

* **System units** (*Customize > Units Setup > System Unit Setup*): set them to match the
  source (mm or m) **before** you import, and keep the display units the same. Wrong
  units break lighting, depth of field and physical cameras.
* **Colour management:** 3ds Max 2024+ uses OCIO (*Rendering > Color Management*); keep
  the OCIO mode with the render engine's view transform. Use legacy gamma 2.2 only for
  old scenes, and never change the gamma per file (unverified per release: check the
  default of your version).
* **Project folder:** use *Set Project Folder*, with relative paths for maps and proxies,
  so the scene moves between machines. Archive with *File > Archive*.

## Bringing models in

| Source | Method | Notes |
|---|---|---|
| Revit | **File Link Manager** (`.rvt` or `.fbx`), or an FBX exported from a 3D view | Link it to update after design changes. Combine by Revit material or category to keep the object count low. Export only the 3D view you need. RVT linking needs the Revit Interoperability component (installed on demand, internet the first time) and reads RVT from the same year and the three previous Revit years (Autodesk help); a newer RVT is reported to fail, so export FBX from Revit instead |
| Rhino | Import `.3dm` (or FBX/OBJ), by layer | Set the mesh quality on import. Check normals |
| SketchUp | Import `.skp` | Check the faces (reversed faces), groups and tags |
| AutoCAD | Link or import `.dwg` | Use it for site context. Combine by layer |

## Clean and optimise

* Attach objects by material where they will not move. Thousands of objects slow
  the viewport and the render more than polygons do.
* Use **instances** for repeated objects (chairs, trees, panels), not copies.
* For heavy assets (trees, cars, furniture sets), use render-engine **proxies**
  (V-Ray proxy, Corona proxy) or xref scenes.
* Reduce the polygons of distant or hidden objects (ProOptimizer), and delete what the
  cameras never see.
* Check scale and normals.

## Materials

* Convert source materials to the render engine (*Scene Converter*), then replace them
  with a library material set. Keep one material per real-world finish.
* Use real-world map scale and consistent texture resolution. Add bump or normal maps
  for close-up surfaces.
* Name the materials like the finish schedule, so changes can be traced to the design.

## Cameras and composition

* Use physical cameras with a correct eye height (about 1.6 m for people views) and
  vertical tilt correction. Lock the camera once the user approves it.
* Keep one named camera per view. Use *Batch Render* to store each view with its camera,
  frame range, output path and scene state, and *Scene States* (or the render engine's
  presets) to save lights and visibility per view.

## Units

* System units are what is stored; display units only change the readout (set both
  before import, above). Unit checks after every link or import: `cad-interop`.

## Render-ready checklist

* [ ] Units, scale and orientation are correct, and the model link is up to date
* [ ] The object count is reasonable, and repeated items are instanced or proxies
* [ ] All maps resolve (*Asset Tracking* shows no missing files), with relative paths
* [ ] Materials are converted and named, with no default grey left
* [ ] Cameras are approved, with tilt corrected and output size set
* [ ] A test render at low quality was reviewed before the final render

## Pitfalls

* **Far from the origin:** a Revit link placed by shared coordinates sits kilometres from
  the scene origin, and the viewport and renders jitter. Link by internal origin.
* **Units set after the import:** changing *System Unit Setup* later does not rescale the
  geometry, so physical cameras, depth of field and light falloff stay wrong. Re-import.
* **Data maps as colour:** normal, bump and roughness maps loaded with sRGB gamma shade
  wrongly; load them as raw/linear (OCIO raw, or override gamma 1.0) and only colour maps as sRGB.
* **Coplanar faces:** finishes modelled on slabs and glass inside frames z-fight in
  renders; offset or delete one of the faces.
* **Absolute paths:** maps and proxies with absolute paths render locally and go missing
  on a render farm; check *Asset Tracking* before submitting.

## Limits

* A Revit link carries geometry, materials and object names, not parameters; scheduling
  or data work stays in Revit.
* RVT files newer than the 3ds Max year do not link; older ones are upgraded on every
  load, which is slow.
* Changing system units does not rescale existing geometry.
* Windows only.

## Resources

SDK, scripting and samples: [references/resources.md](references/resources.md).
