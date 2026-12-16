---
name: civil3d-api
description: Programs Autodesk Civil 3D - the Civil 3D .NET API on top of the AutoCAD .NET API (CivilApplication and CivilDocument, getting surfaces, alignments, profiles, corridors and pipe networks, station and offset maths, surface elevations, styles and label sets, creating objects, rebuilding corridors), the COM API for gaps, and Dynamo for Civil 3D with Python. Use when the user writes or debugs Civil 3D add-ins or Dynamo graphs, extracts data from alignments, surfaces or pipes, or automates repetitive civil design tasks. Not for plain AutoCAD code (autocad-api) or Civil 3D modelling practice (civil3d in modeling).
---

# Civil 3D API

Civil 3D code is AutoCAD .NET code plus the Civil classes. Everything in `autocad-api`
(transactions, document locking, project set-up, deployment) applies here.

## Choose the tool

| Need | Use |
|---|---|
| Repetitive placement and checks by engineers, no compiling | **Dynamo for Civil 3D** (built-in nodes, Python nodes, packages such as Camber and Civil3DToolkit) |
| Commands, tools for a team, complex logic | **.NET API** (C#) |
| A property the .NET API does not expose | The COM API (`AeccXUiLand`, `AeccXLand` interop), as a last resort |
| Exchange only (no automation inside Civil 3D) | LandXML, read with `landxml_summary.py` from the `civil3d` skill |

## .NET project

* Reference the AutoCAD assemblies (see `autocad-api`) plus `AeccDbMgd.dll` (and
  `AeccPressurePipesMgd.dll` for pressure networks), Copy Local = false. The framework
  follows the AutoCAD base release.
* Entry point: `CivilApplication.ActiveDocument` gives the `CivilDocument`. Open the
  objects with the **AutoCAD transaction**, as for any AutoCAD object.

```csharp
var civilDoc = CivilApplication.ActiveDocument;
using var tr = db.TransactionManager.StartTransaction();
foreach (ObjectId id in civilDoc.GetAlignmentIds())
{
    var al = (Alignment)tr.GetObject(id, OpenMode.ForRead);
    double x = 0, y = 0;
    al.PointLocation(al.StartingStation + 20.0, 3.5, ref x, ref y);   // station, offset
    ed.WriteMessage($"\n{al.Name}: {al.Length:F3} -> ({x:F3}, {y:F3})");
}
tr.Commit();
```

## Rules for correct code

* **Collections:** `GetSurfaceIds()`, `GetAlignmentIds()` (site-less only, so also loop
  over `GetSiteIds()` and each site's alignments), `GetPipeNetworkIds()`,
  `CorridorCollection`. Check the type of each object (`TinSurface`, `GridSurface`...).
* **Station and offset:** `Alignment.PointLocation` (station, offset → x, y) and
  `StationOffset` (x, y → station, offset). Both throw when the point is outside the
  alignment, so catch and report. Station equations change the displayed stations, so
  convert with the alignment's station methods, not by adding numbers.
* **Elevations:** `Profile.ElevationAt(station)` and
  `TinSurface.FindElevationAtXY(x, y)`. Both throw outside the data; handle it.
* **Units:** drawing units (`db.Insunits`) and the Civil drawing settings
  (`civilDoc.Settings.DrawingSettings.UnitZoneSettings`). Angles are radians in the API.
* **Styles:** look them up by name in `civilDoc.Styles` (for example
  `AlignmentStyles["Proposed"]`). Fail with a clear message if the template lacks one;
  never create styles silently.
* **Creating objects:** use the static `Create` methods (for example
  `Alignment.Create(civilDoc, name, siteId, layerName, styleName, labelSetName)`), then
  set the properties in the same transaction.
* **Dependent objects:** after you change an alignment, profile or surface, rebuild the
  corridors that use it (`Corridor.Rebuild()`) and check that data shortcuts are up to
  date. Rebuilds are slow: do them once, at the end.
* **Data shortcuts:** objects that come from a shortcut are read-only references. Change
  the source drawing instead.

## Dynamo for Civil 3D

* Use the built-in Civil 3D nodes first, then a package, then a Python node.
* Python nodes run CPython 3. Get the document with
  `Application.DocumentManager.MdiActiveDocument`, and use the same transaction and
  `LockDocument` rules as in C#.
* Run graphs on a copy of the drawing first. Save the graph with the package versions it
  needs, and keep it in source control.

## Test

* Put the maths (station ranges, sorting, checks) in plain classes with unit tests.
* Run the commands on a small test drawing with known alignments and surfaces, and
  compare with values measured in Civil 3D.

Sources: Civil 3D .NET API reference and Developer's Guide (Autodesk), Dynamo for Civil 3D
documentation. Check the members against the reference for your Civil 3D release.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
