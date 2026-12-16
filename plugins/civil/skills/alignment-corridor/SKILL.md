---
name: alignment-corridor
description: Designs and checks road and rail alignments and corridors as data - design criteria (design speed, minimum radius, transitions, superelevation, grades and vertical curves from the applicable standard), horizontal and vertical geometry rules, stationing, typical sections and assemblies, corridor regions and targets, a script that checks LandXML alignments for gaps, kinks, minimum radius and length, and exchange between tools (LandXML, IFC 4.3). Use when the user lays out or reviews an alignment, checks alignment geometry from LandXML, sets up typical sections and corridors, or hands alignments to other tools. Not for Civil 3D commands and drawing set-up (civil3d in modeling) or IFC 4.3 files (ifc-infrastructure).
---

# Alignments and corridors

## 1. Criteria before geometry

Write the design criteria with their source (the national road or rail standard, the
client's requirements) before laying out:

| Item | Depends on |
|---|---|
| Design speed | Road class, terrain, standard |
| Minimum horizontal radius | Speed and maximum superelevation |
| Transition (spiral) length | Speed, radius, superelevation run-off |
| Maximum and minimum grades | Road class, terrain, drainage |
| Vertical curve K-values | Stopping sight distance (crest), comfort and headlight distance (sag) |
| Lane and shoulder widths, crossfall | Road class |

Never take values from memory or this skill; cite the standard clause for each.

## 2. Geometry rules

* Horizontal: tangent → transition → arc → transition → tangent; elements tangent at
  every joint; avoid broken-back curves and short tangents between curves in the same
  direction.
* Vertical: grades joined by parabolic curves; coordinate crest and sag curves with
  horizontal curves (start them together where possible).
* Stationing: one start station per alignment; station equations only when unavoidable,
  documented.
* Check sight distance in 3D for critical locations (intersections, crests).

## 3. Check alignment geometry

```bash
uv run scripts/landxml_alignment.py road.xml --min-radius 250 --tolerance 0.005
```

Lists each element (type, station, length, radius) and flags gaps between elements,
kinks (direction changes at joints), radii below the criterion and a declared length
that differs from the sum of elements (exit code 1). For a whole-file summary
(surfaces, profiles, pipes) use `landxml_summary.py` from `civil3d`.

## 4. Typical sections and corridors

* Build typical sections from components (lanes, kerbs, shoulders, ditches, daylight)
  with parameters for width, crossfall and slopes; one section per road type.
* Corridor regions follow changes of typical section; targets drive widenings and
  daylight to the existing ground.
* Sample frequency fine enough on curves and transitions; check cross sections at
  critical stations (start/end of superelevation, intersections, structures).
* Corridor surfaces (top, datum) feed earthworks (`earthworks`) and drainage design.

## 5. Exchange

* LandXML for alignments, profiles and surfaces between design tools; check every
  export with the script.
* IFC 4.3 alignments and facilities for BIM coordination (`ifc-infrastructure`).
* Keep one owner per alignment; other disciplines reference, never redraw it.

## Units

* Check station and length units (m or ft, survey foot in US), angle and bearing format,
  and grade as % vs ratio; LandXML declares units in its `Units` element.
* General unit checks: `cad-interop`.
