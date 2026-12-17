---
name: bonsai-blenderbim
description: "Authors and edits IFC natively in Bonsai (formerly BlenderBIM), the free IfcOpenShell add-on for Blender. Use when the user installs Bonsai, opens or fixes an IFC without the original authoring tool, edits classes, types or property sets, makes drawings and sheets, runs IDS, clash or BCF from Bonsai, georeferences a project, or scripts Bonsai in Python. Not for rendering in Blender (blender), IfcOpenShell scripts outside Blender (ifc) or FreeCAD (freecad)."
license: MIT
compatibility: "Needs Blender with the Bonsai add-on."
---

# Bonsai (BlenderBIM)

Bonsai edits **IFC natively**: the `.ifc` file is the document, there is no import or
export step. Everything you change is an IfcOpenShell API call, so scripts written for
the `ifc` skill work inside Bonsai too.

## Install

Install the Blender version the Bonsai release supports: Bonsai 0.8.5 (April 2026) needs
Blender 5.1 or newer, and 0.9.x (alpha in December 2026) is current on the download page;
current Blender is 5.3, with 5.2 as the LTS. Check the version table on the extension page,
as an older Blender gets an older build or none (last verified: 2026-12-17). The `ifc`
skill's scripts are tested with IfcOpenShell 0.8.x; check them before relying on them in
a Bonsai 0.9 session. Then *Edit >
Preferences > Get Extensions*, search **Bonsai**, install (from the extensions.blender.org
repository). For daily builds, add the repository
`https://raw.githubusercontent.com/IfcOpenShell/bonsai_unstable_repo/main/index.json`
(Preferences > Get Extensions > Repositories). Docs: <https://docs.bonsaibim.org/>.

## Map of the interface (Properties editor tabs and BIM sidebar)

| Task | Where |
|---|---|
| New project / open / save IFC | *File > New IFC Project*, *File > Open IFC Project*, Ctrl+S saves the IFC |
| Spatial tree (site, building, storeys) | Project Overview tab > Spatial Decomposition |
| Element class, predefined type, attributes | Object Information tab > IFC Class, Attributes |
| Property sets and quantities | Object Information tab > Property Sets / Quantity Sets |
| Types (create, assign, edit) | Type Manager (toolbar) / Object Information > Type |
| Materials, layer sets, profiles | Geometry and Materials tab > Materials, Profiles (in 0.8.x; older builds: Object Information) |
| Classification | Project Overview > Classifications |
| Drawings, sheets, schedules | Drawings & Documents tab |
| Clash detection | Quality & Coordination tab > Clash Detection (IfcClash) |
| IDS validation | Quality & Coordination tab > Quality Control (IfcTester) |
| BCF | Quality & Coordination tab > BCF |
| Georeferencing | Project Overview > Georeferencing |
| Costing, scheduling (5D, 4D) | Facility Management / Construction tabs |

Use the *Tool* shelf (wall, slab, door, window, column, beam tools) instead of plain
Blender meshes (see Pitfalls).

## Scripting inside Bonsai

```python
import bonsai.tool as tool
import ifcopenshell.api.pset, ifcopenshell.util.element as E, ifcopenshell.util.selector as S

model = tool.Ifc.get()                      # the open IFC file
for wall in S.filter_elements(model, "IfcWall, Pset_WallCommon.FireRating=NULL"):
    # reuse the wall's own Pset_WallCommon if it has one: add_pset would create a duplicate
    existing = E.get_psets(wall, should_inherit=False).get("Pset_WallCommon")
    if existing:
        pset = model.by_id(existing["id"])
    else:
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_WallCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"FireRating": "REI 60"})
obj = tool.Ifc.get_object(model.by_type("IfcWall")[0])   # IFC element -> Blender object
element = tool.Ifc.get_entity(obj)                        # Blender object -> IFC element
```

Run scripts from Blender's Scripting workspace. Prefer `ifcopenshell.api` calls: Bonsai
listens to them and keeps the Blender scene in sync.

## Good uses

* Fix an IFC from another tool without a licence for that tool (rename, reclassify
  proxies, add Psets, delete elements).
* Produce IDS, BCF and clash runs in an open-source toolchain.
* Teach IFC: what you see in the panels is the schema.

## Limits to tell users about

* Large federated models (several GB) are slow; use it per discipline.
* Drawing production works but needs more set-up than Revit/Archicad.
* The UI changes between releases. If a panel is not where this table says, check the
  documentation for the installed version.

## Units

* IFC units come from `IfcUnitAssignment` (for example mm), while Blender shows scene
  units; check *Scene > Units* matches the IFC project before editing, and measure a known
  element.
* General unit checks: `cad-interop`.

## Pitfalls

* **Plain meshes:** a Blender mesh is not in the IFC until *Assign Class*; assigning
  everything as `IfcBuildingElementProxy` is the common mistake. Pick the real class.
* **Editing outside the API:** changing Blender objects directly, or with `bpy`, bypasses
  IfcOpenShell, and saving can lose IFC data; use `ifcopenshell.api` calls.
* **Duplicate property sets:** `ifcopenshell.api.pset.add_pset` adds a new set even when
  the element already has one of that name; reuse the existing set, as the script above does.
* **Unit mismatch:** Blender scene units that differ from the IFC's `IfcUnitAssignment`
  make typed dimensions 1000× off; check *Scene > Units* and measure a known element first.
* **Wrong Blender version:** an older Blender gets an older Bonsai build or none; check the
  extension page's version table before installing.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
