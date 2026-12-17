---
name: scan-to-bim
description: "Models existing conditions from point clouds - agreeing scope, LOD and LOA, linking clouds in Revit and Archicad, setting up sections and views to trace, modelling walls, floors, structure and MEP from the cloud, idealised versus as-is tolerances, deviation analysis (cloud versus model heat maps), QA and sign-off, and common pitfalls. Use when the user plans or runs a scan-to-BIM job, writes its scope, models from a point cloud, or checks a model against the scan. Not for registering or cleaning scans (point-cloud-processing) or checking new construction against design (as-built-verification)."
license: MIT
---

# Scan to BIM

## 1. Agree scope before modelling

| Item | Decide |
|---|---|
| Areas | Which buildings, levels, zones; above ceilings, risers, roof, site |
| Elements | Per category - walls, floors, structure, doors, MEP mains only or all |
| LOD per element | From `lod-loin-guide`, for example walls LOD 300, MEP mains LOD 200 |
| LOA | Measured and represented accuracy per element group (USIBD; see `point-cloud-processing`) |
| Modelling rule | Idealised (straight, plumb) or as-is (follows the cloud), with a deviation threshold |
| Hidden items | Not scanned = not modelled, or modelled as assumed and flagged |
| Deliverables | Native model, IFC, deviation report, list of assumptions |

Write it into the BEP or the survey brief; most disputes come from an unwritten modelling rule.

## 2. Set up

* Start from the organisation template (`template-setup`) and the coordinate strategy (`shared-coordinates`).
* **Revit:** link RCP/RCS with *Insert > Point Cloud*, positioned *By Shared Coordinates* or origin to origin as agreed; pin it. See `revit-modeling` for links and worksets.
* **Archicad:** bring E57 or XYZ in as a point cloud object (*File > Interoperability > Merge*, unverified per version), placed at the project origin or survey point.
* Put each cloud on its own workset or layer, so users can unload it.
* Check the cloud against the control markers before the first wall.

## 3. Views for tracing

* Plan views with a thin view range (cut at about 1.0-1.2 m, shallow depth) to show wall lines.
* Sections and elevations per facade and through stairs, shafts and slabs; section boxes in 3D for MEP.
* Use cloud colour by elevation or normal to separate floors, ceilings and walls.
* View templates for "trace" views so every modeller sees the same slice.

## 4. Model by element

| Element | Method |
|---|---|
| Walls | Trace the face in plan at a stated height; check plumb in section; type thickness from the cloud, rounded per the rule |
| Floors / roofs | Pick the top surface at several points; slope or shape-edit where it deflects beyond threshold |
| Columns, beams | Section through each; size to the nearest standard or measured size; check grids against centres |
| Doors, windows | Opening size from the cloud; generic families unless type is needed |
| MEP | Mains and risers by diameter or size from sections; small branches only if in scope |
| Stairs, ramps | Riser and going from section; landings at measured levels |

## 5. Tolerances and deviation

* Idealised: model straight and plumb if the deviation is within the agreed threshold; record where it is not.
* As-is: follow the cloud (in-place or shape-edited elements) where it matters, for example a leaning wall next to new work.
* Deviation analysis: compare model against cloud (Revit add-ins, Navisworks, CloudCompare, vendor tools; check current offerings). In CloudCompare: export the model as a mesh (Revit: FBX or OBJ from a 3D view, same coordinates as the cloud), load both, then *Tools > Distances > Cloud/Mesh Dist* (command line: `CloudCompare -SILENT -O cloud.e57 -O model.obj -C2M_DIST`). Produce heat maps by element with the threshold colours agreed.

Example colour bands, tied to the represented LOA in the scope (USIBD ranges at 95 %; agree the real ones in the scope):

| Represented LOA | Green | Yellow | Red |
|---|---|---|---|
| LOA20 (15-50 mm) | ≤ 15 mm | 15-50 mm | > 50 mm |
| LOA30 (5-15 mm) | ≤ 5 mm | 5-15 mm | > 15 mm |
| LOA40 (1-5 mm) | ≤ 1 mm | 1-5 mm | > 5 mm |
* Elements beyond threshold: fix, or flag with a parameter (for example `Deviation_Note`) and list them in the report.

## 6. QA and sign-off

- [ ] Coordinates and levels match the survey control
- [ ] Every in-scope area and element group modelled; out-of-scope areas noted
- [ ] Deviation report with heat maps, per element group, against the LOA
- [ ] Spot checks: a sample of elements measured in the cloud by a second person
- [ ] Assumptions and hidden items listed; model health per `revit-model-health`
- [ ] Client or surveyor signs off before design starts on the model

## Pitfalls

* **Wrong units or coordinates on link:** the model sits 1000× off or kilometres away;
  check the cloud against the control markers before the first wall.
* **Over-modelling:** tracing every bump costs time and gives a heavy model nobody needs;
  model to the agreed LOD and deviation threshold.
* **Unwritten idealised vs as-is rule:** rework at review; write it into the scope.
* **Old or decimated cloud:** model from the current, full-density registration, and record
  the scan date and cloud file used.
* **Model treated as the survey:** the cloud stays the reference; the model only meets its
  represented LOA.

## Units

* Cloud units (E57, LAS/LAZ, PTS): `point-cloud-processing`. After linking, check one known dimension in the authoring tool.
* Thresholds in the scope (mm) must match the units in the deviation tool.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
