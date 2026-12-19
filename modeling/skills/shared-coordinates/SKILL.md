---
name: shared-coordinates
description: "Sets up and checks one coordinate system across all models and tools. Use when federated models do not line up, a model sits far from the origin, the user writes the BEP coordinate strategy (EPSG, survey point, project base point, true north, height datum), acquires or publishes coordinates in Revit, writes IfcMapConversion on export, or makes a coordination marker model. Not for unit or scale errors in one exchange (cad-interop), CRS transforms and GIS (gis-bim) or Revit API coordinate code (revit-api)."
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
| Angle to true north | Degrees from project north. For a projected CRS this is the angle to **grid north** (map north), from the surveyor's grid bearings: grid and geodetic true north differ by the meridian convergence, which can exceed 1° far from the central meridian |
| Grid or ground distances | Which one the models use. Revit shared coordinates are a rigid move plus one rotation, with **no scale factor**, so the combined scale factor cannot be stored in Revit; agree it with the surveyor and write it here |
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
| Archicad | Project origin, survey point, geo-location | Set the survey point; in the IFC translator export the georeferencing (`IfcMapConversion`) from the survey point. Archicad 29 IFC 4.3 export bug: see `archicad` |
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

**Coordinate check record** (one row per model and check):

| Date | Model and version | Format checked | Marker | Expected E / N / H (m) | Found E / N / H (m) | Deviation (mm) | Tolerance (mm) | EPSG in file | Result | Checked by |
|---|---|---|---|---|---|---|---|---|---|---|

## Pitfalls

* **Revit, far from the origin:** geometry more than about 20 miles (32 km) from the internal origin draws and joins
  badly. Keep the building near the internal origin and put the real coordinates in the
  survey point.
* **Revit, moving the base points:** since 2020.2 the project base point has no clip; the
  survey point still does (last verified: 2026-12-19, Revit 2025 and 2027 help, *Move the
  Survey Point*). Moving the survey point *clipped* shifts the whole survey coordinate
  system against the model, so every shared coordinate changes; moving it *unclipped* only
  picks another reference point in the same system. Prefer *Specify Coordinates at Point* or
  *Acquire Coordinates*, then leave the survey point clipped and pin both points. A pinned
  survey point disables those two tools and *Rotate True North*: unpin it only on purpose.
* **Revit, publishing by accident:** *Publish Coordinates* writes to the linked file and *Acquire Coordinates* reads from it.
  When you close a project after publishing, Revit asks to save the new location in the
  link; answer on purpose, or the links drift apart.
* **Fixing alignment by moving models:** moving geometry in Navisworks or the authoring
  tool hides a wrong coordinate set-up until the next export; correct the shared
  coordinates or *Units and Transform* instead.
* **A different IFC base per export:** internal origin one week, shared coordinates (or
  another Tekla *Location by*) the next, shifts the model; save it in the export setup.

* **Levels reading the wrong height:** a level type's *Elevation Base* (*Project Base
  Point* or *Survey Point*) decides which height the level shows. The survey point
  elevation and the height datum are separate from the project base point elevation; set
  the elevation base in the level type on purpose.

## Limits

* Revit stores no scale factor and no CRS definition in shared coordinates: only an
  offset, an elevation and one rotation. The EPSG code reaches the IFC only through the
  exporter's *Geographic Reference* settings.
* IFC2x3 has no `IfcMapConversion`; the `ePSet_MapConversion` workaround is not read by
  every tool.
* Whether Navisworks places IFC models by `IfcMapConversion` is unverified (last
  verified: 2026-12-17); align by the marker model and *Units and Transform*.
* A wrong survey value typed once is copied consistently into every model; the marker
  check proves the models agree with each other, not with the ground. Only the
  surveyor's control points prove that.

## Units

* Survey coordinates are usually in metres while models may be in mm or feet; check the
  unit of every coordinate you type.
* On civil projects distinguish grid and ground distances (combined scale factor); see
  `gis-bim`.
