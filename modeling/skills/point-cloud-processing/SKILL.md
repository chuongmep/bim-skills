---
name: point-cloud-processing
description: "Plans, registers, cleans and delivers laser scan and photogrammetry point clouds, with a LAS/LAZ header check script and PDAL and CloudCompare commands. Use when the user plans a scan survey (TLS, SLAM, drone), reads a registration report, georeferences or decimates a cloud, removes noise, picks a format (E57, LAS/LAZ, RCP), or writes a scan deliverable spec with USIBD LOA. Not for modelling from the cloud or deviation heat maps (scan-to-bim) or checking new construction (as-built-verification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Point cloud processing

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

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
* Registration needs ReCap Pro, Cyclone, RealWorks or Scene: the free ReCap tier imports,
  views and measures but does not register (Autodesk ReCap product tiers, last verified:
  2026-12-17; current ReCap Pro 2027).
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
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/point-cloud-processing/scripts/pointcloud_summary.py scan.laz         # CRS, unit, bbox, count, classes; exit 1 = findings
pdal info --summary scan.laz                           # bbox, point count, CRS
pdal info --metadata scan.laz                          # full header, scale, offset, VLRs
pdal translate scan.las scan.laz                       # compress LAS to LAZ
pdal translate scan.laz thin.laz filters.voxelcenternearestneighbor \
  --filters.voxelcenternearestneighbor.cell=0.01       # one point per 10 mm voxel (in the CRS unit)
CloudCompare -SILENT -O scan.e57 -SS SPATIAL 0.005 -C_EXPORT_FMT LAS -SAVE_CLOUDS   # 5 mm spacing
```

`pointcloud_summary.py` flags a missing CRS, a non-metre CRS unit (the horizontal unit
of a compound WKT), a CRS with no unit (`unit-unknown`: look the code up), longitude and
latitude in degrees (`geographic-crs`: no size or density; reproject first), a truncated file,
coordinates more than 10 000 units from the origin, an empty file, a scale coarser than
1 mm (`coarse-scale`; pass `--max-scale 0.01` for airborne data), an offset far from the
data (`offset-far-from-data`) and GeoTIFF keys in point formats 6-10
(`geotiff-in-pdrf6+`). It reports density as `points_per_m2`, the mean over the bounding
box (not the point spacing on a surface). `--format issues` writes issues@1. It reads LAS
and LAZ headers, VLRs and LAS 1.4 extended VLRs with the standard library; per-class
counts need uncompressed LAS. For E57 use `pdal info`.

**LAS storage rules** (ASPRS LAS 1.4 R15):

* Coordinates are 32-bit integers times the header scale, plus the offset. A scale of
  0.01 quantises every point to 1 cm, coarser than LOA40/LOA50 needs; ask for 0.001 (mm)
  for building scans. Put the offset near the data (PDAL `writers.las` with
  `offset_x=auto`), or large coordinates overflow the integer range on write.
* Point formats 6-10 must carry the CRS as WKT (and set the WKT bit); GeoTIFF keys there
  are non-conformant, and some readers ignore them.

* Size: a building can be tens to hundreds of GB raw. Index (RCP/RCS) on local SSD; do not open from a network share.
* Deliver per-level or per-zone files plus one overview file.

## 6. Accuracy and the deliverable spec

* **Accuracy** = closeness to true position (proved against control). **Precision** = repeatability, point noise. A tight-looking cloud can still be wrong by centimetres.
* Specify LOA per element group using the USIBD Level of Accuracy (LOA) Specification (v3.1, January 2025; last verified: 2026-12-17), separately for **measured** (the cloud) and **represented** (the model) accuracy.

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
* Revit internal units are feet; check the insertion and scale on link. Revit links only
  ReCap RCP/RCS and draws a limited number of points per view (a display density
  setting), so never judge a cloud's completeness from a Revit view.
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
* **Centimetre steps in a "millimetre" scan:** the LAS scale is 0.01; the data cannot be
  recovered, re-export from the registration project at 0.001.

## Limits

* The script reads headers only: it does not check registration, noise or coverage, and
  it cannot read E57, RCP/RCS or PTS.
* Per-class counts need uncompressed LAS; LAZ counts need `pdal info --stats`.
* Accuracy cannot be read from any file: it needs independent checkpoints (section 6).
* Scanners do not see behind objects, inside walls or above closed ceilings; occluded
  areas stay empty however long you scan from the same setups.
* Decimation is irreversible on the file it is applied to.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
