---
name: gis-bim
description: Integrates GIS and BIM - coordinate reference systems and EPSG codes, projected vs geographic coordinates, height datums, georeferencing IFC (IfcMapConversion, IFC 4.3 IfcMapConversionScaled, IfcProjectedCRS, IFC2X3 property sets), VN-2000 (TM-3 and UTM zones), a script that reads and compares georeferencing across IFC files, bringing BIM into GIS (ArcGIS, QGIS, Cesium, CityGML/3D Tiles) and GIS into BIM (terrain, parcels, utilities), scale factor and grid vs ground distances, and common errors. Use when the user georeferences a model, combines BIM with GIS data, checks why models land in the wrong place on a map, or exchanges data between GIS and BIM tools. Not for the project coordinate strategy inside BIM tools (shared-coordinates in modeling).
---

# GIS and BIM

## 1. Coordinates you must know

| Term | Meaning |
|---|---|
| Geographic CRS | Latitude/longitude on an ellipsoid (e.g. WGS 84, EPSG:4326) |
| Projected CRS | Easting/northing in metres on a map projection (e.g. a national grid or UTM zone; Vietnam: see below) |
| EPSG code | The identifier that removes ambiguity; always store it |
| Height datum | What elevation 0 means (national datum vs ellipsoid height); not the same as the CRS |
| Grid vs ground | Projected distances differ from ground distances by the scale factor; large sites must decide which one the model uses |

**VN-2000 (Vietnam).** Two projected forms on the VN-2000 datum (EPSG:4756):

* UTM 6° zones, k0 = 0.9996: EPSG:3405 (zone 48N, west of 108°E) and EPSG:3406 (zone 49N),
  for medium-scale mapping.
* TM-3 3° zones, k0 = 0.9999, central meridian set per province, used for cadastre and
  construction surveys. EPSG has only a few TM-3 zones (e.g. EPSG:5896, zone 481, 102°E);
  most provincial central meridians have no EPSG code, so the IFC holds a custom CRS name
  (or, in IFC 4.3, IfcWellKnownText). Record projection, central meridian, k0 and false
  easting in the BEP, and fill `MapProjection` ("TM-3") and `MapZone` in IfcProjectedCRS.
* Heights: national height datum (Hòn Dấu), not ellipsoidal heights from GNSS.
* Check the provincial central meridian against the survey report; the official list is
  set by the Ministry's regulations (check the current one).

The project's strategy (one page, in the BEP) is owned by `shared-coordinates`; this
skill covers the GIS side and checks.

## 2. Georeferencing in IFC

* IFC4 and later: `IfcMapConversion` (eastings, northings, orthogonal height, x-axis
  rotation, scale) from the model's context to `IfcProjectedCRS` (name with EPSG code,
  datums, map unit). IFC 4.3 adds `IfcMapConversionScaled` (FactorX/Y/Z on top of Scale,
  e.g. for grid-to-ground) and `IfcWellKnownText` for a CRS without an EPSG code.
* IFC2X3: the `ePSet_MapConversion` and `ePSet_ProjectedCRS` property sets.
* IfcSite latitude/longitude is approximate location only; never rely on it to place a
  model precisely. Cross-check it against the map conversion with pyproj:
  `uv run --with pyproj python -c "from pyproj import Transformer as T; print(T.from_crs(3405, 4326, always_xy=True).transform(580000, 1200000))"`
  (E, N in; longitude, latitude out). A difference of more than a few hundred metres
  means one of the two is wrong.
* Two files with the same map conversion still land apart if their IfcSite placements
  differ; the script compares the site origins.

Check and compare files:

```bash
uv run scripts/georef_check.py arch.ifc str.ifc civil.ifc
uv run scripts/georef_check.py site.ifc --offset-tolerance 0.005 --format json
uv run scripts/georef_check.py a.ifc b.ifc --allow-crs-name "VN-2000 / TM-3 105-45"
```

It reports the map conversion (with IFC 4.3 scale factors), CRS (projection, zone, map
unit) and site location and origin per file, and flags files without georeferencing,
CRS names without an EPSG code (unless allowed by name, written as WKT, or defined by
IfcWellKnownText), and CRS, offset, rotation, scale or IfcSite origin mismatches between
files (exit code 1). Offsets and origins are compared in metres.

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

## 5. Common errors

| Symptom | Likely cause |
|---|---|
| Model kilometres away or in the ocean | Swapped eastings/northings, wrong EPSG, or unit (mm vs m) |
| Rotated model | True north angle applied twice or with the wrong sign |
| Wrong heights | Different height datums, or elevation in the base point and the map conversion |
| Small consistent offset | Datum transformation not applied (e.g. local datum vs WGS 84) |
| Lengths differ from survey | Grid vs ground scale factor |

## Units

* The map unit (IfcProjectedCRS.MapUnit) can differ from the project length unit; the
  script converts both to metres. Missing MapUnit means the project length unit.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
