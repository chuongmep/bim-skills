---
name: cad-interop
description: "Exchanges geometry and drawings between CAD and BIM tools without losing quality - Revit to DWG with layer mapping and export setups, DWG into Revit (link, current view only, clean first), units and origin agreement, DWG/DXF versions and the ODA converter, model exchange with Rhino, SketchUp, 3ds Max and Civil 3D (3DM, SKP, FBX, OBJ, SAT, LandXML), and IFC as the neutral format, with a check after every exchange. Use when the user exports drawings or models from one tool to another, receives CAD files to use in a BIM model, or fixes broken imports (wrong scale, offsets, layers). Not for drafting standards inside AutoCAD (autocad) or Revit sheet sets and PDF issue (revit-documentation)."
license: MIT
---

# CAD and BIM interoperability

## Agree before exchanging

Agree with the receiver, once per project:

* **purpose:** reference background, editable drawing, or model for analysis or
  rendering;
* **format and version:** DWG 2018, IFC4 and so on;
* **units;**
* **coordinates:** origin or shared coordinates (see `shared-coordinates`);
* **layer or category mapping;**
* **naming** of the files.

## Common routes

| From → to | Method | Watch for |
|---|---|---|
| Revit → DWG | *Export > CAD Formats > DWG*, with a saved **export setup** (kept in the template): the layer mapping table for the CAD standard, colours, units, coordinates (shared or internal) | Sheets export their views as xrefs while *Export views on sheets and links as external references* is ticked; untick it for one self-contained file per sheet. Fonts and line weights differ, so check in AutoCAD |
| DWG → Revit | **Link** (not import), *Current view only* for 2D backgrounds, the right units and positioning | Clean the DWG first (purge, audit, delete unused layers and xrefs) with the `autocad` skill |
| Revit → Navisworks | NWC export, or append RVT | Shared coordinates, and the 3D view used for export |
| Rhino ↔ Revit | Rhino.Inside.Revit (design plugin), or SAT/3DM import into families | Closed solids, tolerance, and size near the origin |
| SketchUp → Revit/Archicad | Import `.skp` into a family or in place, as a massing reference | Faces and scale. Treat it as a reference, not as final elements |
| Revit/Rhino/SketchUp → 3ds Max | File Link (RVT/FBX), or 3DM/SKP import (`3dsmax`) | Units, and the object count after combining |
| Civil 3D ↔ others | LandXML for surfaces, alignments and pipes (`civil3d`). DWG through *Export Civil 3D Drawing* | The coordinate system, and the proxies in the plain AutoCAD output |
| Any → any (BIM) | **IFC**, with an agreed MVD and mapping | Check it with `model-health-check`, and `ids-validation` when the project has an IDS |

## Units: the checks that matter

Wrong units are the most common silent exchange error: the file opens, looks right and is
1000× (mm/m), 304.8× (mm/ft) or 25.4× (mm/in) off. This section holds the exchange traps;
tool-specific notes stay in each tool's skill, and the rules for SI output and IFC unit
scales in scripts live in `ifc`.

| Trap | Check |
|---|---|
| Internal vs display units | Tools store one unit and display another (Revit feet, SketchUp inches, IFC per `IfcUnitAssignment`); scripts and APIs see the internal unit |
| Unitless or fixed-unit formats | OBJ and STL carry no unit; glTF is metres; FBX often centimetres; DXF relies on `INSUNITS` (may be unset) |
| Area and volume | Read the file's own area and volume units (IFC `AREAUNIT`/`VOLUMEUNIT`, Revit display units): a Revit or IFC export in mm still carries m² and m³. Square or cube the length factor only when an area or volume is really in the length unit squared or cubed (DXF/CAD geometry, mesh volumes) |
| Angles and slopes | Degrees vs radians in scripts; slope as %, ratio or degrees; bearings vs math angles |
| Imperial | Feet-inches text; US survey foot (1200/3937 m) vs international foot (0.3048 m): 2 ppm, about 0.6 m on a 300 km State Plane easting. NIST/NOAA retired the survey foot at the end of 2022, but older State Plane data still uses it |
| Large coordinates | Easting/northing in m vs mm; far-from-origin geometry loses precision (`shared-coordinates`) |
| Tolerances | Absolute tolerance set in the file's unit (Rhino, CAD); a mm tolerance in a m file is 1000× looser |
| Quantities and properties | Values without a unit column; mixed units across models; currency and carbon factors per unit. SI rules for scripts: `ifc` |

Before trusting any received file or extracted data:

1. Read the declared units (file header, project units, `INSUNITS`, IFC units).
2. Measure one known dimension (door width, grid spacing, level height) and one known area.
3. Check one known coordinate.
4. Store the unit next to every exported number (column name or unit column). Scripts
   keep SI internally and convert only at input and output (`ifc`).
5. Never rescale geometry to "fix" units without finding why they were wrong, and record
   the factor used.

## DWG and DXF

* Save down to the version the receiver uses (`SAVEAS`, or the ODA File Converter, which
  is free, for many files).
* Read the version from the DXF header `$ACADVER`: AC1015 = 2000, AC1018 = 2004,
  AC1021 = 2007, AC1024 = 2010, AC1027 = 2013, AC1032 = 2018 (used by AutoCAD 2018-2027;
  last verified: 2026-12). `dxf_audit.py` prints it.
* Use **DXF** for exchange with scripts and non-Autodesk tools. Check it with
  `dxf_audit.py` from the `autocad` skill.
* Bind xrefs (*Bind* or *eTransmit*) only for issue packages, and keep the live set with
  xrefs.

## Check after every exchange

1. **Units and scale:** declared units, a known dimension and area (see above).
2. **Position:** a known point or marker should sit at the expected coordinates.
3. **Completeness:** element and layer counts compared with the source, and no lost
   text or blocks.
4. **Appearance:** line weights, fonts and hatches in the target tool.
5. Record the export settings with the file, so the next exchange gives the same result.

## Pitfalls

* **Importing instead of linking DWG into Revit:** an import brings its line patterns,
  layers and text styles into the project and cannot be reloaded; link it.
* **Mixed coordinate settings:** exporting some sheets or models with internal and others
  with shared coordinates gives backgrounds that do not overlay; use one saved export setup.
* **Version too new:** a DWG saved in a newer format than the receiver's AutoCAD does not
  open (AC1032 needs 2018 or later); save down.
* **Proxy objects:** Civil 3D, Plant and MEP objects show as proxies or not at all in plain
  AutoCAD; use *Export Civil 3D Drawing* or explode them by agreement.
* **IFC as a round trip:** opening an IFC as native elements, editing and re-exporting
  loses types and data; link the IFC as a reference and edit in the authoring tool.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
