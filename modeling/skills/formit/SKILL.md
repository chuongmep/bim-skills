---
name: formit
description: "Handles Autodesk FormIt, now in maintenance mode with Forma as its successor: product status, moving .axm massing to Revit or Forma, and keeping existing FormIt work going. Use when the user asks whether FormIt is still supported, opens or migrates .axm files, uses the FormIt Converter for Revit, or needs areas per level, Dynamo or a solar study in an existing FormIt model. Not for SketchUp concept work (sketchup), Revit modelling (revit-modeling) or energy and daylight analysis (energy-modeling, daylight-solar)."
license: MIT
compatibility: "Needs Autodesk FormIt for Windows."
---

# FormIt

**Status (last verified: 2026-12-17, Autodesk FormIt product page and Autodesk forum
announcement):** Autodesk put FormIt in maintenance mode: FormIt Pro has not been sold or
renewed since April 2024, FormIt for iPad and FormIt Web were withdrawn after 31 August
2024, and FormIt for Windows is maintained, with critical fixes only, until 2027 (no
exact end date announced). Autodesk moved the concept
modelling capabilities into **Autodesk Forma**. Tell the user this before planning work:

* **New projects:** use Forma (or another supported concept tool such as SketchUp,
  `sketchup`), not FormIt.
* **Existing FormIt work:** finish the stage in FormIt for Windows, move the design to
  Revit (below) or Forma, and archive the `.axm` files with the version used.

FormIt's value was fast massing with real levels and areas that carry into Revit. The
rest of this skill is for maintaining or migrating existing FormIt models.

## Set-up

* Set the **units** (metric or imperial) and the precision before you draw.
* Set the **location** (address on the map) so sun and analysis are correct; import
  site context (satellite image, terrain, DWG/SKP/OBJ context) on its own layer.
* Model at real size near the origin; agree the base point with the Revit team
  (`shared-coordinates`).

## Modelling rules

| Rule | Why |
|---|---|
| Model **solids**, closed and watertight | Only solids get levels, areas and a clean Revit conversion |
| Put each building or block in a **group**; nest groups logically | Geometry outside groups sticks together, like SketchUp |
| Assign **levels** to solids (by elevation) | FormIt calculates gross floor area per level |
| Use **layers** for context, options and phases | Toggle visibility without deleting |
| Apply **materials** per face or group with names you will keep in Revit | Material names carry across |
| Keep context meshes light; purge unused materials | Speed and file size |

* Use **Scenes** for saved views and design options for comparison.
* Check the **area** panel per level against the brief while you design.

## Dynamo in FormIt

* Use the built-in **Dynamo** integration for parametric massing (towers, facades,
  repeated blocks). Graphs placed in FormIt stay editable through their inputs.
* Keep graphs small and parameters named; bake the result to plain geometry before
  handing over if the graph is not needed downstream.

## Analysis

* **Solar / shadow** studies use the location and time; set them before reviewing.
* **Energy analysis** in FormIt relied on Autodesk cloud services that may no longer be
  available in maintenance mode. For new early-stage analysis use Forma's analyses, and
  treat any result as an early comparison, not compliance.

## Revit round trip

1. Install the **FormIt Converter** add-in in Revit (matching your Revit version).
2. From Revit, import the **.axm** file: groups become Revit mass families or generic
   geometry, levels become Revit levels, materials keep their names. Check the exact
   mapping in the add-in version you use.
3. Revit masses can be sent back to FormIt as .axm through the same add-in.
4. In Revit, use **mass floors and Wall/Floor by Face** or remodel with native
   elements (`revit-modeling`). Do not keep mass geometry as the final building.

## When to move to Revit

* The massing, levels and gross area are agreed.
* You need walls, floors, rooms, schedules or drawings.
* More than one person needs to work on the building at the same time.

After the move, treat FormIt as a sketchpad for new options only; do not maintain the
design in both tools.

## Units

* Set the units (metric or imperial) in FormIt settings before sketching. Unit checks
  after sending the model to Revit or importing SketchUp/DWG: `cad-interop`.

## Pitfalls

* **Starting new work in FormIt:** it gets critical fixes only until 2027; use Forma or
  another supported concept tool (see Status).
* **Open geometry:** faces that do not close into a solid get no level areas and convert
  badly to Revit; check each group is a solid before reading areas.
* **Loose geometry** outside groups merges with whatever it touches; put each block in a group.
* **Converter build:** install the FormIt Converter for your Revit year; a build for
  another year does not load.
* **Masses as the final building:** remodel with native or by-face elements in Revit, and
  do not keep the design in both tools.

## Limits

* Maintenance mode: no new features, critical fixes only, Windows only, until 2027.
* Cloud-based analyses may stop working without notice; do not plan deliverables on them.
* The Revit conversion brings masses or generic geometry, not walls, floors or rooms.
* No worksharing: one person per file.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
