---
name: shared-coordinates
description: Sets up and checks one coordinate system across all models and tools - the project coordinate strategy (CRS/EPSG, survey point, project base point, true north, height datum), how each tool stores it (Revit, AutoCAD/Civil 3D, Navisworks, Archicad, Tekla, SketchUp, Rhino, IFC IfcMapConversion), a coordination marker model, and checks that federated models line up. Use when the user starts a multi-discipline project, links or federates models that do not line up, georeferences a model, or writes the coordinate section of a BEP. Not for coordinate maths in Revit API code (revit-api).
---

# Shared coordinates

## 1. Write the strategy (one page, in the BEP)

| Item | Example |
|---|---|
| Coordinate reference system | VN-2000 / a local projected zone, written with its EPSG code |
| Height datum | National datum (for example Hòn Dấu), with the site benchmark value |
| Survey point | Easting, northing, elevation of a named control point |
| Project base point | The grid intersection A/1 at the ground floor level, with its survey coordinates |
| Angle to true north | Degrees, measured from project north |
| Units | Metres for site and civil, millimetres for buildings, both stated |
| Model origin policy | Building models stay near the internal origin. Real coordinates are set through shared coordinates, never by moving geometry kilometres away |

One party (usually the lead designer or the surveyor) owns it. The values are written
once and used everywhere.

## 2. Coordination marker model

Make a small model with markers (pyramids or cylinders, a few metres apart) at the
project base point, the survey point and one grid corner. Distribute it as RVT, DWG
and IFC. Every discipline links it at the start, and checks their own model against it
after every change of position.

## 3. How each tool stores it

| Tool | Where the coordinates live | Set it up with |
|---|---|---|
| Revit | Internal origin, project base point, survey point, *Shared Sites* | Acquire coordinates from the site or marker model, or *Specify Coordinates at Point*. Link with *By Shared Coordinates* |
| AutoCAD / Civil 3D | World coordinates in the drawing, plus an assigned coordinate system | `MAPCSASSIGN`, geographic location. Keep the site drawings in real coordinates |
| Navisworks | Each appended file's units and transform | Append by shared coordinates. Fix them with *Units and Transform*, not by moving the models |
| Archicad | Project origin, survey point, geo-location | Survey point and IFC georeferencing in the translator |
| Tekla | Base points in the project properties | Set the base point. Export IFC with the base point |
| SketchUp / Rhino | Model origin and geo-location, or an EarthAnchorPoint | Keep the model near the origin and record the offset |
| IFC (4 and later) | `IfcMapConversion` + `IfcProjectedCRS` (IFC2x3: `ePSet_MapConversion`) | The exporter settings. Check them with `ifc` in the data plugin |

## 4. Check

* Federate all the models with the marker model in Navisworks or an IFC viewer. The markers
  must coincide within the tolerance you agreed (for example 5 mm).
* Read the georeferencing of each IFC (`IfcMapConversion` values and the EPSG code).
  They should be the same for every discipline.
* Compare a known point (the grid A/1 corner) in each model's shared coordinates with
  the strategy values.
* Record the check result with the date. Re-check after any change of site, link or
  export settings.

## Units

* Survey coordinates are usually in metres while models may be in mm or feet; check the
  unit of every coordinate you type.
* On civil projects distinguish grid and ground distances (combined scale factor); see
  `gis-bim`.
* General unit checks: `cad-interop`.
