---
name: civil3d-api
description: "Programs Autodesk Civil 3D - the Civil 3D .NET API on top of the AutoCAD .NET API (CivilApplication and CivilDocument, surfaces, alignments, profiles, corridors and pipe networks, COGO points and point groups, feature lines, TIN surface creation and breaklines, sample lines and sections, property sets, station and offset maths, surface elevations, styles and label sets, creating objects, rebuilding corridors, CSV export, headless batch with accoreconsole), the COM API for gaps, and Dynamo for Civil 3D with Python. Use when the user writes or debugs Civil 3D add-ins or Dynamo graphs, extracts data from alignments, surfaces or pipes, or automates repetitive civil design tasks. Not for plain AutoCAD code (autocad-api), Civil 3D modelling practice (civil3d in modeling), or alignment design criteria and LandXML checks (alignment-corridor)."
license: MIT
compatibility: "Needs Autodesk Civil 3D on Windows and the .NET SDK to build plug-ins."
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
// using Autodesk.AutoCAD.ApplicationServices; Autodesk.AutoCAD.DatabaseServices;
// using Autodesk.Civil.ApplicationServices; Autodesk.Civil.DatabaseServices;
var doc = Application.DocumentManager.MdiActiveDocument;
var db = doc.Database;
var ed = doc.Editor;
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

* **Collections:** `GetSurfaceIds()`, `GetAlignmentIds()`, `GetPipeNetworkIds()`,
  `CorridorCollection`. Check the type of each object (`TinSurface`, `GridSurface`...).
  `GetAlignmentIds()` returns **every** alignment, sited and site-less;
  `GetSitelessAlignmentIds()` only the site-less ones; `Site.GetAlignmentIds()` only that
  site's. Never add the site loops to `GetAlignmentIds()`: sited alignments are then
  counted twice (Civil 3D .NET API reference, `CivilDocument.GetAlignmentIds`; last
  verified: 2026-12-17).
* **Station and offset:** `Alignment.PointLocation` (station, offset → x, y) and
  `StationOffset` (x, y → station, offset). Both throw when the point is outside the
  alignment, so catch and report. Station equations change the displayed stations, so
  convert with the alignment's station methods, not by adding numbers: the API works in
  raw stations, and `al.GetStationStringWithEquations(rawStation)` gives the label
  (for example raw 1250.0 shows as `1+150.00` after an equation at 1100 back = 1000 ahead).
* **Elevations:** `Profile.ElevationAt(station)` and
  `TinSurface.FindElevationAtXY(x, y)`. Both throw outside the data; handle it.
* **Units and coordinates:** drawing units (`db.Insunits`) and the Civil drawing settings
  (`civilDoc.Settings.DrawingSettings.UnitZoneSettings`). Angles are radians in the API.
  Read `UnitZoneSettings.CoordinateSystemCode` before you report easting and northing:
  an empty code means local coordinates, so say so in the output instead of implying a
  projected grid.
* **Styles:** look them up by name in `civilDoc.Styles` (for example
  `AlignmentStyles["Proposed"]`). Fail with a clear message if the template lacks one;
  never create styles silently.
* **Creating objects:** use the static `Create` methods (for example
  `Alignment.Create(civilDoc, name, siteName, layerName, styleName, labelSetName)`, names
  only, `""` = siteless) or the overload with four `ObjectId`s (`ObjectId.Null` = siteless),
  never a mix; then set the properties in the same transaction.
* **Dependent objects:** after you change an alignment, profile or surface, rebuild the
  corridors that use it (`Corridor.Rebuild()`) and check that data shortcuts are up to
  date. Rebuilds are slow: do them once, at the end.
* **Pipe networks:** `civilDoc.GetPipeNetworkIds()`, then per `Network`
  `GetPipeIds()` and `GetStructureIds()`. A `Pipe` has `StartPoint`, `EndPoint`,
  `InnerDiameterOrWidth` and `Length2D` in drawing units; check `db.Insunits` before
  reporting millimetres or metres.

```csharp
foreach (ObjectId nid in civilDoc.GetPipeNetworkIds())
{
    var net = (Network)tr.GetObject(nid, OpenMode.ForRead);
    foreach (ObjectId pid in net.GetPipeIds())
    {
        var pipe = (Pipe)tr.GetObject(pid, OpenMode.ForRead);
        ed.WriteMessage($"\n{net.Name}/{pipe.Name}: D={pipe.InnerDiameterOrWidth:F3} " +
                        $"from {pipe.StartPoint} to {pipe.EndPoint}");
    }
}
```

## Common objects

| Object | Entry calls |
|---|---|
| COGO points | `civilDoc.CogoPoints` (ids; `Add(point3d, description, useNextPointNumSetting)`; for description keys `Add(point3d, description, useDescriptionKey, matchOnParams, useNextPointNumSetting)`); `CogoPoint.PointNumber`, `Easting`, `Northing`, `Elevation`, `RawDescription` |
| Point groups | `civilDoc.PointGroups` (`Add(name)`, `PointGroup.GetPointNumbers()`, `Update()`) |
| Feature lines | `FeatureLine.Create(name, polylineId, siteId)`; `site.GetFeatureLineIds()`; `GetPoints(FeatureLinePointType.AllPoints)` |
| TIN surfaces | `TinSurface.Create(db, name)`; `AddVertices(points)`; `BreaklinesDefinition.AddStandardBreaklines(...)`; `PointGroupsDefinition.AddPointGroup(id)`; `Rebuild()` |
| Sample lines, sections | `alignment.GetSampleLineGroupIds()`, `SampleLineGroup.GetSampleLineIds()`, `SampleLine.GetSectionIds()` |
| Property sets | `Autodesk.Aec.PropertyData.DatabaseServices.PropertyDataServices.GetPropertySets(obj)` (`AecPropDataMgd`) |

Export COGO points to CSV (inside the transaction above):

```csharp
var lines = new List<string> { "number,name,easting,northing,elevation,description" };
foreach (ObjectId pid in civilDoc.CogoPoints)
{
    var p = (CogoPoint)tr.GetObject(pid, OpenMode.ForRead);
    var ci = CultureInfo.InvariantCulture;   // dot decimals whatever the Windows locale
    lines.Add(string.Join(",", p.PointNumber, p.PointName, p.Easting.ToString("F3", ci),
        p.Northing.ToString("F3", ci), p.Elevation.ToString("F3", ci),
        "\"" + (p.RawDescription ?? "").Replace("\"", "\"\"") + "\""));   // CSV-escape quotes
}
File.WriteAllLines(outPath, lines, new UTF8Encoding(true));   // BOM so Excel reads UTF-8
```

Report alignment or pipe data the same way. For QA findings write `bim-skills/issues@1`
JSON (format in `bcf-workflow`; category `data`, a `data.key` hashed from the check name
and the object handle) so they can go on to BCF.

## Headless batch

Use the batch script `acc_batch.py` of the `autocad-api` skill with `--product C3D` so the Civil
3D objects load (its SKILL.md has the command). If Civil objects still come up as proxies, the
forum practice is to load `AecBase.dbx` with `/ld` (see `references/accoreconsole.md` there;
unverified, confirm on your release). Only core assemblies load: no UI calls.

## Dynamo for Civil 3D

* Use the built-in Civil 3D nodes first, then a package, then a Python node.
* Python engine: CPython3 by default up to Civil 3D 2026, **PythonNet3** in Civil 3D 2027
  (Dynamo 4). Table and migration notes: `references/python-engines.md` in the `dynamo`
  skill. Lock the document and use one transaction, as in C#:

```python
import clr
for name in ("AcMgd", "AcCoreMgd", "AcDbMgd", "AecBaseMgd", "AecPropDataMgd", "AeccDbMgd"):
    clr.AddReference(name)
from Autodesk.AutoCAD.ApplicationServices import Application
from Autodesk.AutoCAD.DatabaseServices import OpenMode
from Autodesk.Civil.ApplicationServices import CivilApplication

adoc = Application.DocumentManager.MdiActiveDocument
db = adoc.Database
civil_doc = CivilApplication.ActiveDocument
names = []
with adoc.LockDocument():
    with db.TransactionManager.StartTransaction() as t:
        for oid in civil_doc.GetAlignmentIds():
            names.append(t.GetObject(oid, OpenMode.ForRead).Name)
        t.Commit()
OUT = names
```
* Run graphs on a copy of the drawing first. Save the graph with the package versions it
  needs, and keep it in source control.

## Limits

* The .NET API does not cover everything in the UI: data-shortcut references cannot be
  edited (change the source drawing), many grading, quantity takeoff and style internals
  are not exposed, and label styles and their text components are only partly exposed.
  Set them up in the template (DWT), not in code.
* Corridors cannot be built from nothing: you need an existing assembly, and custom
  subassemblies come from Subassembly Composer (`.pkt`) or a .NET subassembly project.
* The COM API fills a few gaps, but parts of it are deprecated: check each member for
  your release before relying on it.
* Dynamo for Civil 3D runs only inside an open Civil 3D session; batch work goes through
  accoreconsole (above) or the Automation API for AutoCAD (`aps-api`), which does not
  officially list Civil 3D objects (unverified: check the engine list).

## Test

* Put the maths (station ranges, sorting, checks) in plain classes with unit tests.
* Run the commands on a small test drawing with known alignments and surfaces, and
  compare with values measured in Civil 3D.

Sources: Civil 3D .NET API reference and Developer's Guide (Autodesk), Dynamo for Civil 3D
documentation. Check the members against the reference for your Civil 3D release.

## Pitfalls

* Looping over `GetAlignmentIds()` *and* each site's alignments counts sited alignments
  twice: `GetAlignmentIds()` already returns all of them.
* Adding raw stations to station-equation labels: the API works in raw stations, labels
  come from `GetStationStringWithEquations`.
* `PointLocation`, `StationOffset`, `ElevationAt` and `FindElevationAtXY` throw outside
  the data: catch and report the station or point instead of stopping the run.
* `double.ToString()` uses the Windows locale (comma decimals on many systems): format with
  `CultureInfo.InvariantCulture` for CSV, and double the quotes inside quoted fields.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
