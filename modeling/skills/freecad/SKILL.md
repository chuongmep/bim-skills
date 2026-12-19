---
name: freecad
description: "Models buildings in FreeCAD with the BIM workbench (formerly Arch), including NativeIFC. Use when the user models walls, windows and levels in FreeCAD, chooses NativeIFC or a classic .FCStd document, makes TechDraw drawings, sets IFC types and properties, exports FreeCAD to IFC (also headless with freecadcmd), fixes an IfcOpenShell import error or scripts FreeCAD in Python. Not for Bonsai (bonsai-blenderbim), IfcOpenShell scripts (ifc) or IFC checks after export (model-health-check, ids-validation)."
license: MIT
compatibility: "Needs FreeCAD with the BIM workbench."
---

# FreeCAD (BIM workbench)

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

FreeCAD changes quickly: the Arch and BIM workbenches were merged, and NativeIFC moved
from an add-on into the BIM workbench. Menu names and Python modules below differ
between releases - **check your FreeCAD version** and its wiki page before relying on them.
Current release: 26.3 (3 December 2026; calendar versioning, it follows 1.1; last verified:
2026-12-19).

## Set-up

* Set the **unit schema** (Preferences > General > Units) to metric mm or m before
  modelling, and the BIM defaults (wall width, height, grid) in the BIM preferences.
* Run the **BIM Setup** / project tool (check your version) to create the Site >
  Building > Level (BuildingPart) tree. Every element must sit in a level.
* Model near the origin; store the georeference on the Site and the IFC export
  settings, not by moving geometry (`shared-coordinates`).
* IFC needs **IfcOpenShell**. Most official builds bundle it; if import/export fails,
  check *Python console* > `import ifcopenshell`.

## Parametric objects

| Object | Model it from | Notes |
|---|---|---|
| Wall | a line, sketch or face; width/height/align | Use multi-material for build-ups; join walls with *Add* |
| Structure | a profile or sketch; length | Columns, beams, slabs; set the IFC type (role) |
| Window / Door | a preset or a sketch with wire/frame/panel components | Set *Hosts* to the wall so the opening is cut |
| Space | a solid or bounding walls | Gives areas; set name and number for room schedules |
| Stairs, Roof, Rebar | dedicated tools | Rebar comes from the Reinforcement tools |
| Equipment / Component | any solid | Last resort; always set the IFC class |

* Keep objects parametric: edit the base sketch or properties, not a converted mesh.
* Set the **IFC type** and **IFC properties** on every object; the export uses them.
* Use **materials and multi-materials** from the BIM material tools, not only colours.

## NativeIFC or classic document

| | NativeIFC | Classic (.FCStd) |
|---|---|---|
| Source of truth | the .ifc file itself | the FreeCAD document; IFC is an export |
| Best for | editing an IFC received from others, round-tripping without loss | new design with full parametric history |
| Watch | not every FreeCAD tool writes back to IFC; save often and diff | export mapping decides what IFC gets |

Choose one per file and say which in the project notes.

## Drawings (TechDraw)

* Make plans and sections with **BIM Section planes** and **BIM Views/Shape2DView**,
  then place them on TechDraw pages from a company template (SVG title block).
* Keep the scale and line styles in the template; dimension on the page.
* Section views update with the model; recompute before printing.

## IFC import and export

1. Set the import/export preferences (IFC tab): schema (IFC2X3 or IFC4), export of
   base quantities, faceted versus extruded geometry, and whether to export the
   parametric model. Names and defaults vary - check your version.
2. Export the **Site/Building** object, not loose objects, so the spatial structure
   comes through.
3. Re-open the IFC in a viewer and check it with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Automation

* Every GUI action echoes Python in the **Python console** (enable it in View > Panels):
  copy those lines to build macros.
* Store macros in the macro folder and keep them under version control.
* Headless: `freecadcmd script.py` (or `FreeCADCmd` on Windows) runs without the GUI
  for batch IFC export or conversion. GUI-only modules (TechDraw page export, view
  providers) may not work headless.
* Pattern: open document, `doc.recompute()`, then call the IFC exporter on the Site
  object. A ready script is in [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/freecad/assets/export_ifc.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/freecad/assets/export_ifc.py): copy it
  and run `FC_IN=house.FCStd FC_OUT=house.ifc freecadcmd export_ifc.py` (Windows forms
  are in the file). It exits 1 when no IFC was written: `exportIFC.export()` itself only
  prints a message when IfcOpenShell is missing. Older releases used the
  module `exportIFC`.
* Headless exports carry material colours but not object colours; for those pass the
  `colors` dictionary (`{object name: (r, g, b)}`) to `exportIFC.export()`.

## Units

* FreeCAD stores lengths in mm internally whatever the unit schema shows; Python scripts
  get mm values (or `Quantity` objects), so convert explicitly. Unit checks: `cad-interop`.

## Pitfalls

* **Edit and re-export an imported IFC:** importing into a classic document and exporting
  again loses GUIDs and data; open received files as NativeIFC.
* **Part booleans:** a Part cut or fusion turns a wall into a plain shape that exports as
  a proxy; use BIM *Add/Remove* so it stays a wall or slab.
* **Loose objects:** objects outside a Level, or an export of loose objects, lose the
  spatial structure; place everything in a Level and export the Site or Building.
* **Windows without a host** do not cut the wall; set *Hosts*.
* **Headless and version drift:** `freecadcmd` cannot run GUI-only modules, and the IFC
  exporter module moved between releases; check both for your version.

## Limits

* NativeIFC writes back only what IfcOpenShell can represent for the edited objects:
  Part booleans and Draft objects added to a NativeIFC file may be stored as faceted
  geometry, not as parametric walls or extrusions.
* TechDraw output needs more set-up than Revit or Archicad for a full drawing set; no
  sheet collections or revision schedules of the same depth.
* `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/freecad/assets/export_ifc.py` was checked against the 26.3 source, not run on a real FreeCAD; try
  it on a copy.
* Large models (tens of thousands of objects) recompute slowly; split by building or level.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
