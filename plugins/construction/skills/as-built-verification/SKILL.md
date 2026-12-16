---
name: as-built-verification
description: Verifies what was built against the model and prepares as-built models - tolerances by element and standard, survey and laser-scan capture planning, registration and georeferencing of point clouds, scan-vs-BIM deviation analysis (heat maps, tolerance classes), recording and resolving deviations, updating the model to as-built, and as-built model acceptance before handover. Use when the user checks construction against the model with scans or surveys, sets tolerances, analyses deviations, or produces and accepts as-built models. Not for converting scans into a new model of an existing building (scan-to-bim, planned) or progress status (progress-tracking).
---

# As-built verification

## 1. Agree tolerances

* Use the tolerances of the contract and standards (for example ISO 1803/ISO 4463 for
  general setting out, national tolerance standards, the specification per trade).
* Set them per element type and check type: position, level, verticality, flatness
  (for example floor flatness classes), opening sizes, MEP routes.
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

## 3. Register and align

* Register the scans to the **project control network**, not to the model. Report the
  registration error (for example RMS of targets).
* Bring the cloud into the shared coordinates (`shared-coordinates`). Aligning the cloud
  to the model with best fit hides real deviations; use it only for local checks and say
  so.

## 4. Analyse deviations

* Compare the cloud with the model (Navisworks, Revit with a scan plug-in, Autodesk
  ReCap, Cintoo, Verity, CloudCompare). Produce a heat map with **tolerance classes**
  (within tolerance, warning, out of tolerance).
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
