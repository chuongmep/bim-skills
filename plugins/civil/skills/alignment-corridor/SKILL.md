---
name: alignment-corridor
description: "Designs and checks road and rail alignments and corridors as data - design criteria (design speed, minimum radius, transitions, superelevation, grades and vertical curves from the applicable standard), horizontal and vertical geometry rules, stationing, typical sections and assemblies, corridor regions and targets, a script that checks LandXML alignments for gaps, kinks, minimum radius, length, maximum grade and crest/sag K-values, and exchange between tools (LandXML, IFC 4.3). Use when the user lays out or reviews an alignment, checks alignment geometry from LandXML, sets up typical sections and corridors, or hands alignments to other tools. Not for Civil 3D commands and drawing set-up (civil3d in modeling), Civil 3D .NET or Dynamo code (civil3d-api) or IFC 4.3 files (ifc-infrastructure)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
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

Never take values from memory or this skill; cite the clause of the national road or rail
standard in force (edition checked) for each.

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
uv run scripts/landxml_alignment.py road.xml --max-grade 6 --min-k-crest 30 --min-k-sag 20
```

Horizontal: lists each element (type, station, length, radius) and flags gaps, kinks,
radii below the criterion, elements without a `length` (curves are recomputed as R x delta)
and a declared length that differs from the sum of elements. Station equations with
`staInternal` are applied to the reported stations.

Vertical (`Profile/ProfAlign`): grades between PVIs in %, and for each ParaCurve,
UnsymParaCurve or CircCurve the K-value K = L / |g2 - g1| (length per 1 % of grade
change; m/% in metric files). Flags grades over `--max-grade`, crest and sag curves
below `--min-k-crest` / `--min-k-sag` and overlapping curves (lengthOut of one curve plus
lengthIn of the next against the PVI spacing). Profile stations go through the same
station equations. Exit code 1 on findings.

Transitions and superelevation: `--min-spiral-length` flags short spirals,
`--max-superelevation` (percent) checks the `FullSuperelev` of each `Superelevation`
block, and `--min-runoff` the run-off from `BeginRunoffSta` to `FullSuperSta`.

For a whole-file summary (surfaces, profiles, pipes) use `landxml_summary.py` from
`civil3d`.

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

* The script reports the `Units` element of the file. Watch US survey foot vs
  international foot, and grade as % vs ratio.

## Pitfalls

* No findings is not a pass when `unchecked_joints` is above 0: joints after a spiral
  without a PI cannot be checked, so inspect them in the design tool.
* Give K-value criteria in the file's unit: a metric K of 30 m/% compared with a US file
  in ft/% passes crest curves about three times too short.
* The script does not check the crossfall of typical sections: review it in the corridor
  at the critical stations.
* A corridor sampled too coarsely on curves and transitions cuts corners in the surfaces
  and the volumes that `earthworks` takes from them.
