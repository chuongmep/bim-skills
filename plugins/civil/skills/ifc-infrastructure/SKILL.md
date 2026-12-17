---
name: ifc-infrastructure
description: "Works with IFC 4.3 (ISO 16739-1:2024) for infrastructure - the new facility classes (IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility and their parts), alignments (IfcAlignment with horizontal, vertical and cant layouts and their segments), linear placement and referents (stations), courses, earthworks and geotechnical elements, how to test what an exporter writes, and a script that summarises facilities and checks alignment geometry (tangency, gaps, vertical continuity, zero-length end segments, lengths) in the file's length and angle units. Use when the user exports, receives or checks IFC 4.3 road, rail or bridge models, asks how alignments or stationing work in IFC, or validates an alignment in IFC. Not for general IFC querying and editing (ifc in the data plugin) or LandXML alignments (alignment-corridor)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IFC 4.3 for infrastructure

## 1. What IFC 4.3 adds

| Concept | Classes | Notes |
|---|---|---|
| Facilities | IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility, IfcFacility | Replace IfcBuilding for infrastructure |
| Facility parts | IfcRoadPart, IfcRailwayPart, IfcBridgePart, IfcMarinePart, IfcFacilityPartCommon | IfcFacilityPart itself is abstract; the kind of part is `PredefinedType` |
| Alignment | IfcAlignment → IfcAlignmentHorizontal / Vertical / Cant → IfcAlignmentSegment | Business logic in segments (`DesignParameters`), geometry in IfcCompositeCurve / IfcGradientCurve / IfcSegmentedReferenceCurve |
| Linear placement | IfcLinearPlacement, IfcReferent (stations, kilometre posts) | Place elements by distance along an alignment |
| Road and rail elements | IfcPavement, IfcCourse, IfcKerb, IfcRail, IfcTrackElement, IfcSign... | Check the class list in the standard before mapping |
| Earth and ground | IfcEarthworksCut, IfcEarthworksFill, IfcGeotechnicalStratum, IfcBorehole | Volumes and ground models |

IFC 4.3 is an ISO standard; tool support varies. Confirm which entities your exporter
writes and which your receivers read, with a test file, before agreeing it in the BEP:
export a short alignment with one of each segment type, a facility with parts and one
element per class you need, run the script and the buildingSMART validation service on
it, and open it in two independent viewers. Support changes with every release of
Civil 3D, OpenRoads, 12d and Allplan, so record the tool version with the result.

## 2. Alignment rules

* Horizontal segments: LINE, CIRCULARARC, CLOTHOID and other transition types, each with
  start point, start direction (in the project's plane angle unit, radians or degrees),
  start and end radius (0 = straight, positive = counter-clockwise, i.e. a left turn) and length. Consecutive segments must be tangent unless a kink is intended.
* Vertical segments: CONSTANTGRADIENT, PARABOLICARC (and others) with start distance,
  horizontal length, start height and start/end gradient. Each segment starts where the
  previous one ends.
* Horizontal and vertical layouts should cover the same length.
* Every layout (horizontal, vertical, cant) ends with a segment of length 0 that marks
  the end point (buildingSMART validation rule ALB015).
* Stationing: IfcReferent with the station value; agree the start station with the
  designers.

## 3. Check a file

```bash
uv run scripts/ifc_alignment_info.py road.ifc
uv run scripts/ifc_alignment_info.py road.ifc --tolerance 0.001 --format json
```

Lists facilities and parts, and per alignment the segment types, lengths (m), minimum
radius and grade range. Flags: not IFC4X3, missing horizontal or vertical layout,
missing zero-length end segment, tangency breaks, gaps between segment start points
(after LINE and CIRCULARARC), vertical discontinuities, length mismatch, and an IFC4X3
file with no alignment at all (exit code 1). As information it lists alignments that are
not aggregated to IfcProject or referenced by a facility, and alignments without
IfcReferent stations.
`--tolerance` is in metres and `--angle-tolerance` in radians, whatever the file units;
joints after transition curves other than CLOTHOID are counted as `unchecked_joints`.
Then:

* georeferencing with `georef_check.py` (`gis-bim`);
* properties and classes with `ifc` and IDS checks (data and coordination plugins);
* the alignment against the design source with `landxml_alignment.py`
  (`alignment-corridor`).

## 4. Exchange checklist

* [ ] Schema IFC4X3 (the exact header the receiver expects), MVD agreed
* [ ] Facilities and facility parts (with PredefinedType) used instead of buildings and storeys
* [ ] Every alignment layout ends with a zero-length segment (ALB015)
* [ ] Alignments with business logic segments, not only 3D polylines
* [ ] Georeferenced with IfcMapConversion and an EPSG code
* [ ] Elements classified and with the property sets required by the client
* [ ] Viewed in at least two independent viewers before issue

## Units

* Lengths, radii, heights and stations are in the project LENGTHUNIT (often mm from
  building tools); directions in PLANEANGLEUNIT. The script converts both; check one
  known station and elevation after export.

## Pitfalls

* A missing zero-length end segment (ALB015) is among the most common validation errors
  from exporters: check every layout, horizontal, vertical and cant.
* The kind of part (CARRIAGEWAY, TRACK, PIER, DECK...) is `PredefinedType`; `UsageType`
  only says how the part divides the facility (LONGITUDINAL, LATERAL, VERTICAL, REGION).
  Putting PIER in `UsageType` is invalid.
* Script tolerances are in metres and radians whatever the file units, while the file's
  values are in its LENGTHUNIT (often mm): do not scale `--tolerance` to the file.
* A file that opens in a viewer is not a valid one: run the buildingSMART validation
  service before agreeing an exporter in the BEP.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
