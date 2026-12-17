---
name: gis-bim
description: "Integrates GIS and BIM - coordinate reference systems and EPSG codes, projected vs geographic coordinates, height datums, georeferencing IFC (IfcMapConversion, IFC 4.3 IfcMapConversionScaled, IfcProjectedCRS, IFC2X3 property sets), national grids with local zones that have no EPSG code, a script that reads, checks (unit scale, true north) and compares georeferencing across IFC files, bringing BIM into GIS (ArcGIS, QGIS, Cesium, CityGML/3D Tiles) and GIS into BIM (terrain, parcels, utilities), scale factor and grid vs ground distances, and common errors. Use when the user georeferences a model, combines BIM with GIS data, checks why models land in the wrong place on a map, or exchanges data between GIS and BIM tools. Not for the project coordinate strategy inside BIM tools (shared-coordinates in modeling)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# GIS and BIM

## 1. Coordinates you must know

| Term | Meaning |
|---|---|
| Geographic CRS | Latitude/longitude on an ellipsoid (e.g. WGS 84, EPSG:4326) |
| Projected CRS | Easting/northing in metres on a map projection (e.g. a national grid or UTM zone) |
| EPSG code | The identifier that removes ambiguity; always store it |
| Height datum | What elevation 0 means (national datum vs ellipsoid height); not the same as the CRS |
| Grid vs ground | Projected distances differ from ground distances by the scale factor; large sites must decide which one the model uses |

**National grids with local zones.** Many national grids (for example OSGB36, RD New,
Gauss-Krüger) also have local transverse Mercator zones with their own central meridian and
scale factor, used for cadastre and construction surveys; many of these zones have no EPSG
code. Then the IFC holds a custom CRS name (or, in IFC 4.3, IfcWellKnownText): record the
projection, central meridian, k0 and false easting in the BEP, fill `MapProjection` and
`MapZone` in IfcProjectedCRS, and check the zone against the survey report. Heights refer
to the national height datum, not to ellipsoidal heights from GNSS.

The project's strategy (one page, in the BEP) is owned by `shared-coordinates`; this
skill covers the GIS side and checks.

## 2. Georeferencing in IFC

* IFC4 and later: `IfcMapConversion` (eastings, northings, orthogonal height, x-axis
  rotation, scale) from the model's context to `IfcProjectedCRS` (name with EPSG code,
  datums, map unit). **Scale converts the project length unit to the map unit**: a model
  in millimetres on a metre CRS needs Scale 0.001 (a metre model: 1.0). Some exporters
  write 1.0 for a mm model, which puts every point 1000 times too far from the false
  origin; the script flags it as `unit-scale`. IFC 4.3 adds `IfcMapConversionScaled` (FactorX/Y/Z on top of Scale,
  e.g. for grid-to-ground) and `IfcWellKnownText` for a CRS without an EPSG code.
* IFC2X3: the `ePSet_MapConversion` and `ePSet_ProjectedCRS` property sets.
* IfcSite latitude/longitude is approximate location only; never rely on it to place a
  model precisely. Cross-check it against the map conversion with pyproj:
  `uv run --with pyproj python -c "from pyproj import Transformer as T; print(T.from_crs(27700, 4326, always_xy=True).transform(530000, 180000))"`
  (E, N in; longitude, latitude out). A difference of more than a few hundred metres
  means one of the two is wrong.
* Two files with the same map conversion still land apart if their IfcSite placements
  differ; the script compares the site origins.

Check and compare files:

```bash
uv run scripts/georef_check.py arch.ifc str.ifc civil.ifc
uv run scripts/georef_check.py site.ifc --offset-tolerance 0.005 --format json
uv run scripts/georef_check.py a.ifc b.ifc --allow-crs-name "Site grid TM 3-01"
```

It reports the map conversion (with IFC 4.3 scale factors and the effective scale), CRS
(projection, zone, map unit), site location and origin, and the rotation implied by the
context TrueNorth, per file. It flags files without georeferencing, CRS names without an
EPSG code (`EPSG:n`, `urn:ogc:def:crs:EPSG::n` or the opengis.net URI; unless allowed by
name, written as WKT, or defined by IfcWellKnownText), a Scale that does not match the
project and map units (`unit-scale`), a TrueNorth that disagrees with the map rotation by
more than `--north-tolerance` (default 5°; grid and true north differ by the meridian
convergence), and CRS, offset, rotation, effective scale or IfcSite origin mismatches
between files (exit code 1). Offsets and origins are compared in metres.

This skill owns the georeferencing rules; `field-bim` (setting out) and `bridge-bim`
(stations to coordinates) warn when a model breaks them and point here.

## 3. BIM into GIS

* Export IFC with georeferencing, then load into the GIS (ArcGIS Pro, QGIS with IFC
  plug-ins or FME) or convert to CityGML, 3D Tiles or I3S for web viewers (Cesium,
  ArcGIS).
* Reduce detail: GIS users need envelopes, spaces and key assets, not every fitting.
* Keep the IFC GlobalId as an attribute so features link back to the model.

## 4. GIS into BIM

* Terrain: DTM or survey TIN to a surface (Civil 3D, Revit toposolid, LandXML).
* Context: building footprints and heights, roads, parcels, utilities, protected zones.
* Transform to the project CRS once, in a GIS or FME, and document the transformation;
  never move data by eye.

## Units

* The map unit (IfcProjectedCRS.MapUnit) can differ from the project length unit; the
  script converts both to metres. Missing MapUnit means the project length unit (the
  script's assumption): give MapUnit explicitly, as EPSG grids are in metres.

## Pitfalls

| Symptom | Likely cause |
|---|---|
| Model kilometres away or in the ocean | Swapped eastings/northings, wrong EPSG, or unit (mm vs m) |
| Model about 1000 times too far from the false origin, or features 1000 times too large | mm model with Scale 1.0 on a metre CRS (needs 0.001); `unit-scale` finding |
| Rotated model | True north angle applied twice or with the wrong sign |
| Wrong heights | Different height datums, or elevation in the base point and the map conversion |
| Small consistent offset | Datum transformation not applied (e.g. local datum vs WGS 84) |
| Lengths differ from survey | Grid vs ground scale factor |
| Model placed from IfcSite latitude/longitude is hundreds of metres off | That location is approximate; place with the map conversion |

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
