---
name: point-cloud-processing
description: "Registers and prepares laser scan and photogrammetry point clouds for design use - scanner types (terrestrial, mobile/SLAM, photogrammetry, drone LiDAR), registration with targets, cloud-to-cloud and control points, error reports and acceptance, georeferencing to survey control, cleaning, segmentation and classification, decimation, formats (E57, LAS/LAZ, RCP/RCS, PTS/XYZ), PDAL and CloudCompare commands, a LAS/LAZ header check script, tools, file sizes and indexing, accuracy versus precision, and a deliverable spec with USIBD LOA levels. Use when the user plans a scan survey, registers or cleans scans, checks a registration report, picks a point cloud format, or writes a scan deliverable spec. Not for modelling from the cloud (scan-to-bim)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Point cloud processing

## 1. Pick the capture method

| Method | Typical use | Strengths | Watch for |
|---|---|---|---|
| Terrestrial laser scanner (TLS) | Building interiors, facades, plant rooms | Highest accuracy, dense | Many setups, shadows behind objects |
| Mobile / SLAM (handheld, backpack, trolley) | Fast interiors, corridors, large floors | Speed, few setups | Drift over long loops; tie to control |
| Photogrammetry (camera, drone) | Facades, roofs, textured context | Colour, cheap capture | Needs texture and light; scale from control |
| Drone LiDAR | Sites, topography, roofs, vegetation | Coverage, ground under canopy | Lower density on walls; flight permits |

Combine methods (TLS for the building, drone for the site) and register them to the same control.

## 2. Register

* **Target-based:** spheres or checkerboards seen from several setups. Robust, auditable.
* **Cloud-to-cloud:** surface overlap (30 % or more is a common rule of thumb). Fast, but can creep on long, featureless runs.
* **Control points:** surveyed targets (total station or GNSS) that fix the whole network to site coordinates and stop drift.
* Read the **registration report**: per-link residual, overall mean and max error, overlap, and which links were weak or removed.
* Acceptance: agree the max residual against the LOA required (section 6) before capture; re-scan or add control where links fail.

## 3. Georeference

* Tie the registered cloud to the project survey control and CRS from `shared-coordinates`.
* Keep the export near the origin or with a stated offset; huge coordinates cause float jitter in Revit and other tools.
* For civil and large sites (grid vs ground scale, CRS transforms) see `gis-bim`.

## 4. Clean, segment, reduce

| Step | What to do |
|---|---|
| Noise | Remove stray points (statistical outlier filter), mixed edge pixels, reflections from glass and mirrors |
| Moving objects | Delete people, vehicles, doors in motion; scan out of hours where possible |
| Segmentation | Split by level, zone or building, so users load only what they need |
| Classification | Ground, building, vegetation, MEP (manual or ML); LAS has standard class codes |
| Decimation | Uniform spacing (for example 5-10 mm for modelling, coarser for context); keep the full-density master |
| Colour / intensity | Keep both; intensity helps on dark or colourless scans |

## 5. Formats and tools

| Format | Use |
|---|---|
| E57 | Vendor-neutral exchange; structured (per setup) or unstructured |
| LAS / LAZ | Airborne and drone LiDAR, classification codes; LAZ is compressed |
| RCP / RCS | Autodesk ReCap project and per-scan files; what Revit, AutoCAD and Navisworks link |
| PTS / PTX / XYZ | Plain text; simple but large and loses structure |

Tools (check current offerings and format support): Autodesk ReCap, Leica Cyclone, Trimble RealWorks, FARO Scene, CloudCompare (open source), PDAL (open-source pipelines).

Check and convert from the command line:

```bash
uv run scripts/pointcloud_summary.py scan.laz         # CRS, unit, bbox, count, classes; exit 1 = findings
pdal info --summary scan.laz                           # bbox, point count, CRS
pdal info --metadata scan.laz                          # full header, scale, offset, VLRs
pdal translate scan.las scan.laz                       # compress LAS to LAZ
pdal translate scan.laz thin.laz filters.voxelcenternearestneighbor \
  --filters.voxelcenternearestneighbor.cell=0.01       # one point per 10 mm voxel (in the CRS unit)
CloudCompare -SILENT -O scan.e57 -SS SPATIAL 0.005 -C_EXPORT_FMT LAS -SAVE_CLOUDS   # 5 mm spacing
```

`pointcloud_summary.py` flags a missing CRS, a non-metre CRS unit (the horizontal unit
of a compound WKT), an EPSG code with no unit key (`unit-unknown`: look the code up),
coordinates more than 10 000 units from the origin and an empty file. It reads LAS and LAZ
headers, VLRs and LAS 1.4 extended VLRs with the standard library; per-class counts need
uncompressed LAS. For E57 use `pdal info`.

* Size: a building can be tens to hundreds of GB raw. Index (RCP/RCS) on local SSD; do not open from a network share.
* Deliver per-level or per-zone files plus one overview file.

## 6. Accuracy and the deliverable spec

* **Accuracy** = closeness to true position (proved against control). **Precision** = repeatability, point noise. A tight-looking cloud can still be wrong by centimetres.
* Specify LOA per element group using the USIBD Level of Accuracy specification (check current version), separately for **measured** (the cloud) and **represented** (the model) accuracy.

Deliverable spec checklist:

- [ ] Scope (areas, interiors, above ceilings, roof, site) and excluded zones
- [ ] Required LOA per area or element group, and how it is proved
- [ ] CRS, height datum, control point list, units
- [ ] Registration report with residuals and checkpoint results
- [ ] Formats (E57 master plus RCP or LAS for users), density, colour/intensity
- [ ] File split (by level/zone), naming per `naming-convention`
- [ ] Photos / panoramas, scan date, scanner model and calibration date

## Units

* E57 is in metres by specification. LAS/LAZ store scaled integers in the unit of the CRS in the header (US State Plane clouds are often in US survey feet), with a scale and offset; read them with `pointcloud_summary.py` or `pdal info --metadata` before linking.
* Revit internal units are feet; check the insertion and scale on link.
* Scanner software may export in the session's display units (mm, ft) for PTS/XYZ; the file does not say, so record it.
* General unit checks: `cad-interop`.

## Pitfalls

* **Low residuals, wrong cloud:** registration residuals measure fit between scans, not
  position; prove accuracy on independent checkpoints not used in the registration.
* **Cloud-to-cloud creep:** long corridors and featureless runs drift even with good
  overlap; add targets or control along them.
* **Reflections:** glass, mirrors and polished floors create ghost points behind them;
  clean them before anyone models from the cloud.
* **Thinning the master:** decimate working copies only; a decimated master cannot be undone.
* **Unknown units:** LAS in State Plane is often in US survey feet, and PTS/XYZ carry no
  unit at all; read the header or record the unit (see Units).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
