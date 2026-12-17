---
name: rhino-api
description: "Rhino programming and automation - RhinoCommon scripts and plug-ins (Python 3 or C# in the Rhino 8 ScriptEditor, rhinoscriptsyntax, C# plug-ins), reading .3dm files without Rhino through rhino3dm, units and tolerances, layers, attributes and user text, geometry types, transforms and undo, a .3dm inspection script for BIM handover, and driving Rhino and Grasshopper from Claude through an MCP server (rhinomcp, McNeel RhinoAI). Use when the user writes or debugs Rhino scripts, processes .3dm files in Python, prepares a Rhino model for Revit, IFC or Speckle, or wants Claude to model in Rhino directly. Not for manual Rhino modelling practice, commands and tolerances by project type (rhino-modeling), Grasshopper definitions (grasshopper) or Rhino.Inside.Revit (rhino-inside-revit)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Plug-ins and in-app scripts need Rhino 8; the script reads .3dm files without Rhino."
---

# Rhino API

RhinoCommon and rhino3dm code is below. To let Claude drive a running Rhino or Grasshopper
over MCP (rhinomcp, McNeel RhinoAI and others), read [references/mcp.md](references/mcp.md).

## Where the code runs

| Context | Language | Use for |
|---|---|---|
| Rhino 8 ScriptEditor (`ScriptEditor` command) | Python 3 (CPython, via Python.NET), IronPython 2, C# | Scripts inside Rhino, with the full RhinoCommon API |
| `rhinoscriptsyntax` (`import rhinoscriptsyntax as rs`) | Python | Quick scripts; wraps RhinoCommon and uses ids |
| C# plug-in (`.rhp`, the Rhino templates for .NET) | C# | Commands and UI you ship to others |
| **rhino3dm** (`pip install rhino3dm`, MIT) | Python, JS, .NET | Read and write `.3dm` **without Rhino**: servers, CI, data pipelines. Geometry and attributes only; no Rhino commands, meshing or booleans |
| Rhino.Compute / Hops | REST | Run Rhino or Grasshopper headless (see the `grasshopper` skill) |

Packages in ScriptEditor scripts: `# r: numpy` or `# requirements: numpy, requests`,
or a PEP 723 `# /// script` block (unverified: McNeel documents it on pages marked
Rhino 9; test it in your Rhino 8 service release before relying on it). C# scripts use `#r "nuget: Package, version"`.

## Rules for correct code

1. **Units and tolerance first.** Read `doc.ModelUnitSystem`,
   `doc.ModelAbsoluteTolerance` and `doc.ModelAngleToleranceRadians`, and pass the
   tolerance to every geometry operation (booleans, joins, intersections, offsets).
   Never hard-code `0.001`.
2. **Undo.** One user action should be one undo step. In Python and C# commands Rhino
   records the undo for you. In event handlers and other code, wrap the work in
   `doc.BeginUndoRecord("Name")` and `doc.EndUndoRecord(sn)`.
3. **Add objects with attributes.** Call `doc.Objects.AddBrep(brep, attrs)`, with
   `attrs.LayerIndex`, `attrs.Name` and `attrs.SetUserString("IfcClass", "IfcWall")` set,
   then call `doc.Views.Redraw()` once at the end, not per object.
4. **Layers by full path.** Find a layer with `doc.Layers.FindByFullPath("Walls::External", -1)`
   and create a missing one with a parent id. Names are not unique; full paths are.
5. **Check results.** RhinoCommon returns `null`/`None` or an empty array on failure,
   for example from `Brep.CreateBooleanUnion` or `Curve.Offset`. Check before using the
   result, and report it with the input id.
6. **Valid geometry.** Check `brep.IsValid` and `brep.IsSolid`. Naked edges and tiny
   edges (below the tolerance) break exports to Revit and IFC.
7. **Transforms.** Use `Transform.Translation`, `Transform.Rotation(angle, axis, centre)`
   and `Transform.Scale`, and call `geometry.Transform(xform)` on a duplicate
   (`DuplicateBrep()`) if the original must stay unchanged.
8. **Block instances.** Read the definition (`InstanceDefinition`) and the
   `InstanceXform`. Geometry in a definition is in block coordinates.
9. **Never block the UI** with long loops. Show progress with `Rhino.UI.StatusBar` and
   allow escape with `RhinoApp.EscapeKeyPressed`.

## Inspect a .3dm (no Rhino needed)

```bash
uv run scripts/rhino_inspect.py massing.3dm
uv run scripts/rhino_inspect.py facade.3dm --require-key IfcClass --require-key Level --format json
```

The report lists units, tolerances, object counts by type and layer, blocks, user-text
keys and the extents. It flags:

* model units that are missing (`None`, `Unset`) or custom; any real unit
  (Millimeters, Decimeters, Microns, Feet, Yards, Miles, ...) is accepted;
* objects (block instances included, through their definition) more than 10 km from the
  origin in X, Y or Z, where precision is lost in Revit and IFC;
* objects on the default layer;
* empty leaf layers;
* objects missing a required user-text key.

Unnamed objects and hidden or locked layers are listed for information, not as findings.
Exit code 1 means there are findings; 2 a missing or unreadable file.

## Handover to BIM (Revit, IFC, Speckle)

This is the one home for the Rhino → BIM handover checklist; `rhino-modeling` and
`computational-design` point here.

* One layer per category or IFC class. User text `IfcClass`, `Name`, `Level` and any
  property the receiving model needs.
* Closed, valid solids. Model close to the origin and record the real-world offset
  separately.
* Use the receiving model's units, or state the conversion.
* Routes: Rhino.Inside.Revit (the `rhino-inside-revit` skill), Speckle connectors, or
  IFC export. Then validate the result with the `data` and `coordination` skills.

Sources: developer.rhino3d.com (scripting guides), rhino3dm on PyPI (9.2.0, MIT; checked
on pypi.org), read December 2026. Check the RhinoCommon API reference for your Rhino version.

## Pitfalls

* rhino3dm reads and writes geometry and attributes only: meshing, booleans and Rhino
  commands need Rhino or Rhino.Compute.
* RhinoCommon returns `None` or an empty array on failure (`Brep.CreateBooleanUnion`,
  `Curve.Offset`) instead of throwing: check every result and report the input id.
* Layer names are not unique: find layers by full path (`FindByFullPath`), or objects land
  on a same-named layer under another parent.
* Block definition geometry is in block coordinates: apply `InstanceXform` before
  measuring or exporting it.
* `Transform` changes the geometry in place: transform a duplicate when the original must
  stay.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
