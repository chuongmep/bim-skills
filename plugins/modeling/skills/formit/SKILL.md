---
name: formit
description: Models early-stage massing in Autodesk FormIt - units and site set-up, sketching and solids, levels and gross area, groups and materials, importing context, the Revit round trip (FormIt Converter add-in, AXM and RVT), Dynamo in FormIt for parametric massing, simple solar and energy analysis, and knowing when to move the design to Revit. Use when the user designs concept massing in FormIt, needs areas per level, or moves a FormIt model to or from Revit. Not for detailed Revit modelling (revit-modeling) or SketchUp concept work (sketchup).
---

# FormIt

FormIt is a concept tool. Its value is fast massing with real levels and areas that
carry into Revit. Features differ between FormIt, FormIt Pro and the web version -
check the current version and licence.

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
* **Energy analysis** (Insight-based) needs a sign-in and cloud service and works on
  massing levels - check the current availability. Treat results as early comparisons,
  not compliance.

## Revit round trip

1. Install the **FormIt Converter** add-in in Revit (matching your Revit version).
2. From Revit, import the **.axm** file: groups become Revit mass families or generic
   geometry, levels become Revit levels, materials keep their names. Check the exact
   mapping in the add-in version you use.
3. Revit masses can be sent back to FormIt as .axm through the same add-in. FormIt Pro
   can also open or export .rvt directly - check your version.
4. In Revit, use **mass floors and Wall/Floor by Face** or remodel with native
   elements (`revit-modeling`). Do not keep mass geometry as the final building.

## When to move to Revit

* The massing, levels and gross area are agreed.
* You need walls, floors, rooms, schedules or drawings.
* More than one person needs to work on the building at the same time.

After the move, treat FormIt as a sketchpad for new options only; do not maintain the
design in both tools.

## Units

* Set the units (metric or imperial) in FormIt settings before sketching; check a known
  dimension after sending the model to Revit or importing SketchUp/DWG.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
