---
name: ifc-infrastructure
description: Works with IFC 4.3 (ISO 16739-1:2024) for infrastructure - the new facility classes (IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility, IfcFacilityPart), alignments (IfcAlignment with horizontal, vertical and cant layouts and their segments), linear placement and referents (stations), courses, earthworks and geotechnical elements, export support in civil tools, and a script that summarises facilities and checks alignment geometry (tangency, vertical continuity, lengths). Use when the user exports, receives or checks IFC 4.3 road, rail or bridge models, asks how alignments or stationing work in IFC, or validates an alignment in IFC. Not for general IFC querying and editing (ifc in the data plugin) or LandXML alignments (alignment-corridor).
---

# IFC 4.3 for infrastructure

## 1. What IFC 4.3 adds

| Concept | Classes | Notes |
|---|---|---|
| Facilities | IfcRoad, IfcRailway, IfcBridge, IfcMarineFacility, IfcFacility | Replace IfcBuilding for infrastructure; parts are IfcFacilityPart (with usage such as carriageway, track, pier) |
| Alignment | IfcAlignment → IfcAlignmentHorizontal / Vertical / Cant → IfcAlignmentSegment | Business logic in segments (`DesignParameters`), geometry in IfcCompositeCurve / IfcGradientCurve / IfcSegmentedReferenceCurve |
| Linear placement | IfcLinearPlacement, IfcReferent (stations, kilometre posts) | Place elements by distance along an alignment |
| Road and rail elements | IfcPavement, IfcCourse, IfcKerb, IfcRail, IfcTrackElement, IfcSign... | Check the class list in the standard before mapping |
| Earth and ground | IfcEarthworksCut, IfcEarthworksFill, IfcGeotechnicalStratum, IfcBorehole | Volumes and ground models |

IFC 4.3 is an ISO standard; tool support varies. Confirm which entities your exporter
writes and which your receivers read, with a test file, before agreeing it in the BEP.

## 2. Alignment rules

* Horizontal segments: LINE, CIRCULARARC, CLOTHOID and other transition types, each with
  start point, start direction (radians), start and end radius (0 = straight, sign =
  side) and length. Consecutive segments must be tangent unless a kink is intended.
* Vertical segments: CONSTANTGRADIENT, PARABOLICARC (and others) with start distance,
  horizontal length, start height and start/end gradient. Each segment starts where the
  previous one ends.
* Horizontal and vertical layouts should cover the same length.
* Stationing: IfcReferent with the station value; agree the start station with the
  designers.

## 3. Check a file

```bash
uv run scripts/ifc_alignment_info.py road.ifc
uv run scripts/ifc_alignment_info.py road.ifc --tolerance 0.001 --format json
```

Lists facilities and parts, and per alignment the segment types, lengths, minimum radius
and grade range. Flags: not IFC4X3, missing horizontal or vertical layout, tangency
breaks, vertical discontinuities and length mismatch (exit code 1). Then:

* georeferencing with `georef_check.py` (`gis-bim`);
* properties and classes with `ifc` and IDS checks (data and coordination plugins);
* the alignment against the design source with `landxml_alignment.py`
  (`alignment-corridor`).

## Units

* Read the length unit from the project; alignment station values and cant are in that
  unit. Check one known station and elevation after export.
* General unit checks: `cad-interop`.

## 4. Exchange checklist

* [ ] Schema IFC4X3 (the exact header the receiver expects), MVD agreed
* [ ] Facilities and facility parts used instead of buildings and storeys
* [ ] Alignments with business logic segments, not only 3D polylines
* [ ] Georeferenced with IfcMapConversion and an EPSG code
* [ ] Elements classified and with the property sets required by the client
* [ ] Viewed in at least two independent viewers before issue

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
