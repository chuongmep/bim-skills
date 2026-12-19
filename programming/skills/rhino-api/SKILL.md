---
name: rhino-api
description: "Rhino programming and automation - RhinoCommon scripts and plug-ins (Python 3 or C# in the Rhino 8 and 9 ScriptEditor, rhinoscriptsyntax, C# plug-ins and their .NET target), reading .3dm files without Rhino through rhino3dm, units and tolerances, layers, attributes and user text, geometry types, transforms and undo, a .3dm inspection script for BIM handover (ids, SI extents, geometry checks, issues JSON), and driving Rhino and Grasshopper from Claude through an MCP server (rhinomcp, McNeel RhinoAI). Use when the user writes or debugs Rhino scripts, processes .3dm files in Python, prepares a Rhino model for Revit, IFC or Speckle, or wants Claude to model in Rhino directly. Not for manual Rhino modelling practice, commands and tolerances by project type (rhino-modeling), Grasshopper definitions (grasshopper) or Rhino.Inside.Revit (rhino-inside-revit)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Plug-ins and in-app scripts need Rhino 8 or 9; the script reads .3dm files without Rhino."
---

# Rhino API

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

RhinoCommon and rhino3dm code is below. To let Claude drive a running Rhino or Grasshopper
over MCP (rhinomcp, McNeel RhinoAI and others), read [references/mcp.md](references/mcp.md).

## Where the code runs

| Context | Language | Use for |
|---|---|---|
| Rhino 8 and 9 ScriptEditor (`ScriptEditor` command) | Python 3 (CPython, via Python.NET), IronPython 2, C# | Scripts inside Rhino, with the full RhinoCommon API |
| `rhinoscriptsyntax` (`import rhinoscriptsyntax as rs`) | Python | Quick scripts; wraps RhinoCommon and uses ids |
| C# plug-in (`.rhp`, the Rhino templates for .NET) | C# | Commands and UI you ship to others |
| **rhino3dm** (`pip install rhino3dm`, MIT) | Python, JS, .NET | Read and write `.3dm` **without Rhino**: servers, CI, data pipelines. Geometry and attributes only; no Rhino commands, meshing or booleans |
| Rhino.Compute / Hops | REST | Run Rhino or Grasshopper headless (see the `grasshopper` skill) |

Packages in ScriptEditor scripts: `# r: numpy` or `# requirements: numpy, requests`,
or a PEP 723 `# /// script` block (documented for Rhino 9; on Rhino 8 test it in your
service release first). C# scripts use `#r "nuget: Package, version"`.

Versions (last verified: 2026-12-17): Rhino 9 shipped in autumn 2026, Service Release 1
(9.1) on 4 December 2026 (McNeel forum); Rhino 8 is still supported. Check Help > About.

## C# plug-ins: target framework

| Rhino | Runtime | Target |
|---|---|---|
| 7 | .NET Framework 4.8 | `net48` |
| 8 (Windows, Mac) | .NET Core: .NET 7 at launch, .NET 8 by default from 8.20; on Windows `/netfx` falls back to .NET Framework (deprecated path) | `net8.0`; add `net48` (multi-target) only for users who start Rhino 8 with `/netfx` |
| 9 (Windows, Mac) | .NET 10; `/netfx` still works but is deprecated | McNeel's guide says `net10.0`; the RhinoCommon 9.1 NuGet package targets `net8.0` and `net48`, and McNeel staff on the forum recommend `net8.0`. A `net8.0` build loads on Rhino 8.20+ and 9; use `net10.0` only for .NET 10 APIs, and re-check the guide |

Sources: developer.rhino3d.com "Moving to .NET Core"; nuget.org RhinoCommon 9.1; McNeel
forum "RhinoCommon NuGet target" (last verified: 2026-12-17).

## Rules for correct code

1. **Units and tolerance first.** Read `doc.ModelUnitSystem`,
   `doc.ModelAbsoluteTolerance` and `doc.ModelAngleToleranceRadians`, and pass the
   tolerance to every geometry operation (booleans, joins, intersections, offsets).
   Never hard-code `0.001`: it is 1 mm in a metre model and 0.001 mm in a millimetre one.
   Rule of thumb: tolerance 1/100 to 1/1000 of the smallest feature; for BIM handover in
   mm, 0.01-0.1 mm.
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
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/rhino-api/scripts/rhino_inspect.py massing.3dm
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/rhino-api/scripts/rhino_inspect.py facade.3dm --require-key IfcClass --require-key Level --format json
```

The report lists units, tolerances (also in metres), object counts by type and layer,
blocks, user-text keys and the extents in model units and in metres (`bounding_box_m`).
It flags, with the id of every object concerned:

* model units that are missing (`None`, `Unset`) or custom; any real unit
  (Millimeters, Decimeters, Microns, Feet, Yards, Miles, ...) is accepted;
* objects (block instances included, through their definition) more than 10 km from the
  origin in X, Y or Z, where precision is lost in Revit and IFC;
* objects on the default layer;
* empty leaf layers;
* objects missing a required user-text key;
* with `--check-geometry`: invalid breps, extrusions and meshes, and with
  `--solid-layer Walls` open ones on that layer and its sub-layers;
* with `--max-tolerance-mm 0.1`: an absolute tolerance coarser than that.

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/rhino-api/scripts/rhino_inspect.py facade.3dm --require-key IfcClass --check-geometry --solid-layer Walls --format issues
```

`--format issues` writes issues@1 JSON (one issue per object, `data.key` from rule and
object id) for `bcf-workflow` or `qaqc-report`. Unnamed objects and hidden or locked
layers are listed for information, not as findings. Exit code 1 means there are findings;
2 a missing or unreadable file.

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

## Limits

* **rhino3dm** reads and writes geometry and attributes only: no meshing of breps, no
  booleans, no Rhino commands, no Grasshopper. `IsValid` there is openNURBS's check, not
  Rhino's full `Check` command with its log.
* **Rhino.Compute** is not free headless Rhino: production runs on Windows Server under
  McNeel core-hour billing (per core per hour, team without seat licences; desktop
  machines cannot draw core-hour licences). Check the current rate on McNeel's developer
  guide ("Licensing & Billing") before budgeting.
* **Threads:** RhinoCommon document access is not thread-safe. Only geometry work on
  duplicated objects may run in parallel; add results to the document on the UI thread.
* **MCP servers** run code in the user's Rhino session with the user's rights; there is
  no sandbox ([references/mcp.md](references/mcp.md)).

## Pitfalls

* A C# plug-in built only for `net48` is the deprecated path in Rhino 8 and 9, and one built
  only for `net8.0` fails when a user starts Rhino 8 with `/netfx`: target `net8.0`, and
  multi-target `net48` only if such users exist.
* A model in metres with the default tolerance 0.001 has a 1 mm tolerance: too coarse for
  joinery and facade details.
* Object ids survive save and reopen, but `Copy`/`Paste` and block explode create new
  ids: re-run the inspection after such edits before you key BCF topics on them.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
