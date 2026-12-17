---
name: as-built-verification
description: "Verifies what was built against the model and prepares as-built models - tolerances by element and standard, survey and laser-scan capture planning, registration and georeferencing of point clouds, scan-vs-BIM deviation analysis (CloudCompare cloud-to-mesh, heat maps, a script that sorts distances into tolerance classes), recording and resolving deviations, updating the model to as-built, and as-built model acceptance before handover. Use when the user checks construction against the model with scans or surveys, sets tolerances, analyses deviations, or produces and accepts as-built models. Not for converting scans into a new model of an existing building (see scan-to-bim), scan registration and cleaning (see point-cloud-processing) or progress status (see progress-tracking)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# As-built verification

## 1. Agree tolerances

* Use the tolerances of the contract and standards (for example ISO 1803/ISO 4463 for
  general setting out, DIN 18202 for flatness and verticality in German-speaking markets,
  the national execution standards for concrete and survey work, the specification per
  trade); check the current editions.
* Set them per element type and check type: position, level, verticality, flatness
  (for example floor flatness classes), opening sizes, MEP routes. Many are asymmetric
  (a slab level of +5 / -10 mm): record both sides.
* Agree the acceptance rule for scans too: every scan has noise and outliers, so state
  the share of points that must be within the limits (for example 95 %).
* Record them in one table that the surveyor, the contractor and the checker all use.

## 2. Capture

| Method | Use | Accuracy note |
|---|---|---|
| Total station survey | Key points, grids, levels, anchors | Highest per point |
| Terrestrial laser scanner | Structure, MEP, facades, full rooms | Plan the scan positions and targets |
| Mobile or SLAM scanner | Large interiors, quick coverage | Check against control points |
| Drone photogrammetry | Earthworks, roofs, site | Ground control points needed |

Plan the capture at the right time: before the next trade covers the work (before the
ceiling closes, before the pour).

Set the scan accuracy you ask for with the USIBD Level of Accuracy classes (see
`point-cloud-processing`); the scan must be several times more accurate than the
tolerance you check.

## 3. Register and align

Register to the **project control network**, not to the model, and report the
registration error: see `point-cloud-processing`.

## 4. Analyse deviations

* Compare the cloud with the model (Navisworks, Revit with a scan plug-in, Autodesk
  ReCap, Cintoo, Verity, CloudCompare). Produce a heat map with **tolerance classes**
  (within tolerance, warning, out of tolerance).
* With CloudCompare from the command line (export the model zone as OBJ in the same
  coordinates; check the options against your CloudCompare version):

  ```bash
  CloudCompare -SILENT -O scan.e57 -O model.obj -C2M_DIST -MAX_DIST 0.10 \
      -C_EXPORT_FMT ASC -ADD_HEADER -SEP COMMA -SAVE_CLOUDS
  uv run scripts/deviation_classes.py scan_C2M.asc --tolerance 0.010 --warning 0.020
  ```

  (CloudCompare names the saved file after the cloud with a suffix and time stamp; rename it.)
  The script counts points per class (within, warning, out), with percentages, min, max,
  mean and RMS. `--tolerance-minus` / `--tolerance-plus` (and `--warning-minus` /
  `--warning-plus`) set asymmetric limits. It exits 1 when points are out, or, with
  `--max-out-percent 5`, only when more than 5 % are out (the agreed acceptance rule).
* Check each out-of-tolerance area: is it a construction error, a design change not in
  the model, or a scan artefact?
* Record each real deviation as an issue (BCF) with the location, measured value,
  tolerance and photo.

## 5. Resolve and update

* Construction errors: the contractor fixes or the designer accepts with a decision
  recorded.
* Accepted deviations and site changes: **update the model** to the as-built position
  when they matter for operation (MEP routes, openings, risers, structural changes).
* Mark the model with the as-built status and the survey date per zone.

## 6. As-built acceptance

Before handover check:

* model status and revision, the survey reference, and the deviation register closed;
* the as-built information requirements (AIR) of the client, checked with IDS
  (coordination plugin);
* that the model, the point clouds and the reports are in the CDE with their metadata.

## Pitfalls

* Aligning the cloud to the model by best fit hides real deviations: register to the
  control network, and use best fit only for local checks, saying so in the report.
* One run over the whole cloud lets a good slab hide a bad wall: crop the cloud and run
  `deviation_classes.py` per element group or zone.
* A model zone exported in internal coordinates or in mm puts every point out of
  tolerance: export the OBJ in the scan's coordinates and unit.
* A scan taken after the next trade covers the work cannot verify it: schedule the capture
  before ceilings close and before pours.
