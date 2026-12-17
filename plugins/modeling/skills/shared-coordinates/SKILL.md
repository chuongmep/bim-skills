---
name: shared-coordinates
description: "Sets up and checks one coordinate system across all models and tools - the project coordinate strategy (CRS/EPSG, survey point, project base point, true north, height datum), how each tool stores it (Revit, AutoCAD/Civil 3D, Navisworks, Archicad, Tekla, SketchUp, Rhino, IFC IfcMapConversion), a coordination marker model, and checks that federated models line up. Use when the user starts a multi-discipline project, links or federates models that do not line up, georeferences a model, or writes the coordinate section of a BEP. Not for coordinate maths in Revit API code (revit-api) or GIS integration and CRS transforms (gis-bim)."
license: MIT
---

# Shared coordinates

## 1. Write the strategy (one page, in the BEP)

| Item | Example |
|---|---|
| Coordinate reference system | The projected CRS with its EPSG code, for example ETRS89 / UTM zone 32N (EPSG:25832), a NAD83 State Plane zone or OSGB36 / British National Grid (EPSG:27700). For a national grid, check the central meridian and scale of the local zone. If no EPSG entry matches the survey (central meridian, scale factor, false easting, the transformation parameters), write the full definition as WKT or a PROJ string |
| Height datum | National datum (for example NAVD88 or EVRF2019), with the site benchmark value |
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
| Revit | Internal origin, project base point, survey point, *Shared Sites* | Acquire coordinates from the site or marker model, or *Specify Coordinates at Point*. Link with *By Shared Coordinates*. IFC export: *Coordinate Base = Shared Coordinates*, and in recent exporters fill the EPSG code on the *Geographic Reference* tab so `IfcMapConversion` is written (IFC4) |
| AutoCAD / Civil 3D | World coordinates in the drawing, plus an assigned coordinate system | Civil 3D and Map 3D: `MAPCSASSIGN` or *Drawing Settings*. Plain AutoCAD: `GEOGRAPHICLOCATION`. Keep the site drawings in real coordinates |
| Navisworks | Each appended file's units and transform | Append by shared coordinates. Fix them with *Units and Transform*, not by moving the models |
| Archicad | Project origin, survey point, geo-location | Set the survey point; in the IFC translator export the georeferencing (`IfcMapConversion`) from the survey point |
| Tekla | Base points in the project properties | Set the base point. IFC export: *Location by* = that base point, the same for every export |
| SketchUp / Rhino | Model origin and geo-location, or an EarthAnchorPoint | Keep the model near the origin and record the offset |
| IFC (4 and later) | `IfcMapConversion` + `IfcProjectedCRS` (IFC2x3: `ePSet_MapConversion`) | The exporter settings above; full exporter options: `ifc`, references/export-mapping.md |

## 4. Check

* Federate all the models with the marker model in Navisworks or an IFC viewer. The markers
  must coincide within the tolerance you agreed (for example 5 mm).
* Compare the georeferencing of every IFC (`IfcMapConversion` values and the EPSG code)
  with the georeferencing check script in `gis-bim`
  (`georef_check.py arch.ifc str.ifc mep.ifc`). They should be the same for every
  discipline.
* Compare a known point (the grid A/1 corner) in each model's shared coordinates with
  the strategy values.
* Record the check result with the date. Re-check after any change of site, link or
  export settings.

## Pitfalls

* **Revit, far from the origin:** geometry more than about 20 miles (32 km) from the internal origin draws and joins
  badly. Keep the building near the internal origin and put the real coordinates in the
  survey point.
* **Revit, moving the base points:** Revit 2020.2 removed the clipped/unclipped toggle on the project base point and survey
  point, so old instructions that say "unclip, then move" no longer apply. Moving either
  point changes the coordinates every element reports; prefer *Specify Coordinates at
  Point* or *Acquire Coordinates*, and pin both points afterwards.
* **Revit, publishing by accident:** *Publish Coordinates* writes to the linked file and *Acquire Coordinates* reads from it.
  When you close a project after publishing, Revit asks to save the new location in the
  link; answer on purpose, or the links drift apart.
* **Fixing alignment by moving models:** moving geometry in Navisworks or the authoring
  tool hides a wrong coordinate set-up until the next export; correct the shared
  coordinates or *Units and Transform* instead.
* **A different IFC base per export:** internal origin one week, shared coordinates (or
  another Tekla *Location by*) the next, shifts the model; save it in the export setup.

## Units

* Survey coordinates are usually in metres while models may be in mm or feet; check the
  unit of every coordinate you type.
* On civil projects distinguish grid and ground distances (combined scale factor); see
  `gis-bim`.
