---
name: clash-detection
description: "Run clash detection on IFC models with IfcOpenShell - hard (intersection) clashes, clearance (soft) clashes and duplicate elements, within one model or across federated discipline models, plus a federation check that the models share one origin, map conversion and storey levels. Outputs a table, raw JSON or bim-skills issues JSON for triage and BCF. Use when the user asks to find clashes, collisions, interferences, overlaps or duplicates in .ifc files, to check MEP against structure, to federate or align models, or to run a clash matrix without Navisworks. Not for Navisworks Clash Detective or NWD/NWC files (navisworks-clash), ACC Model Coordination clashes (aps-api), planning which tests and tolerances to use (clash-matrix), or grouping and assigning results (clash-triage)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Clash detection (IFC)

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

`https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py` federates one or more IFC files, builds a triangulated geometry
tree and runs one or more clash tests. `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/federation_check.py` checks first that
the models line up. Both pin `ifcopenshell>=0.8.4,<0.9`: IfcOpenShell 0.9 still has the
clash calls (`clash_intersection_many`, `clash_clearance_many`, `clash_collision_many`),
but its geometry tree rejects the shapes the default iterator produces
(`RuntimeError: Tree backend 'opencascade.brep' requires native brep elements` in
`tree.add_element`), so the script needs porting before the pin can move (tested with
0.9.0.post1, last verified: 2026-12-17).

## Quick start

```bash
# 0. Do the models line up? (schema, map conversion, origin, storey levels; no geometry, fast)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/federation_check.py ARC.ifc STR.ifc MEP.ifc

# Hard clashes between beams and ducts (one or several files)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py STR.ifc MEP.ifc --a "IfcBeam, IfcColumn" --b "IfcDuctSegment, IfcPipeSegment"

# Clearance: ducts closer than 50 mm to slabs
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py STR.ifc MEP.ifc --mode clearance --clearance 0.05 --a IfcDuctSegment --b IfcSlab

# Duplicates (copy/paste, double-loaded links), per model
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py ARC.ifc --mode duplicates

# Whole clash matrix from a config file, as issues JSON for triage/BCF
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py *.ifc --config clash-matrix.json --format issues --output clashes.json
```

PowerShell does not expand `*.ifc` for native programs: list the files
(`ARC.ifc STR.ifc MEP.ifc`) or use `(Get-ChildItem *.ifc).FullName`.

Exit code `0` = no clashes, `1` = clashes found or something was not checked (every test
skipped, a set without any shape, the services of an IFC2X3 model no test selects; see the
`NOT CHECKED` lines), `2` = bad input (also a class name no IFC schema declares, e.g.
`IfcWal`, or a misspelt config key). Progress goes to stderr. `federation_check.py` exits 1 when the models do not line up.

## Federation check (run it first)

Clashes between models that are not aligned are fiction. `federation_check.py` compares
every model with the first: F01 schema, F02 `IfcMapConversion` or the IFC2X3
`ePSet_MapConversion` (same CRS, eastings, northings and height in metres, rotation and
effective scale `Scale x map unit / project unit`, present in all or none), F03 element
placement extents overlap (allowing `--gap`, 50 m), F04 storeys of the same name at the same
elevation (`--storey-tolerance`, 10 mm; without a common name, by elevation only), F05
intersections of grid axes with the same tags (`--grid-tolerance`, 10 mm). `OK` names only
what was compared. Read the `Not compared` lines: without a common grid, a horizontal shift
inside the gap does not show, so compare one grid intersection (for example A/1) by hand. The table also prints each model's originating
application, exporter version, MVD and length unit. `ifc_clash.py` federates models in
their own engineering coordinates and does **not** apply `IfcMapConversion`: export every
model with the same coordinate base (Revit: shared coordinates) or fix it at the source.

## Choosing the sets

* `--a` / `--b` are IfcOpenShell selector queries: a comma-separated list of classes
  (`"IfcBeam, IfcColumn"`), optionally with filters (`'IfcWall, Name="WAL-EXT-200-01"'`,
  `"IfcPipeSegment, Pset_PipeSegmentTypeCommon.Reference=DRAINAGE"`). Classes include
  subclasses.
* `--a-models` / `--b-models` restrict a set to model files whose **file name** matches a
  glob (`"*MEP*"`). This is how you clash discipline against discipline when both models
  contain similar classes. Models with the same file name are told apart by their folder.
* IFC2X3 has no `IfcDuctSegment`, `IfcPipeSegment` or `IfcCableCarrierSegment`: services are
  `IfcFlowSegment`, `IfcFlowFitting` and `IfcFlowTerminal`. A class the model's schema lacks
  selects nothing there (warning on stderr). Give IFC2X3 models their own sets
  (`"schemas": ["IFC2X3"]` in the config) or ask for IFC4.
* Without `--b` the A set is checked against itself. Each pair is reported once, also when
  the A and B sets overlap (`--a IfcElement --b IfcBeam`).
* A test whose model globs or query match nothing is logged as `skipped` on stderr; when
  every test is skipped the run warns and exits 1.
* `IfcOpeningElement`, `IfcAnnotation` and `IfcGrid` are always excluded, as are elements
  without a representation. `IfcSpace` and `IfcVirtualElement` are excluded unless you
  pass `--include-spaces` (config key `"include_spaces": true`): use it when access or
  maintenance zones are modelled as spaces; otherwise model them as solids of a clashable
  class (a proxy or generic model exported as `IfcBuildingElementProxy`).

## Modes and tolerances

| Mode | Reports | Key option | Default |
|---|---|---|---|
| `intersection` | solids overlapping deeper than the tolerance, plus a collision pass | `--tolerance` (m), `--no-collision` | 0.01 |
| `clearance` | solids closer than the required gap; overlapping pairs as `collision`, distance 0 | `--clearance` (m) | 0.05 |
| `duplicates` | same IFC class, bounding boxes equal within tolerance | `--dup-tolerance` (m) | 0.001 |

* The 10 mm default suits coordination runs (same as the `clash-matrix` template). Go down
  to 2 mm only for fabrication checks: it finds every touching joint and floods the report.
* Collision pass (intersection mode): the intersection engine misses overlaps whose solids
  share coplanar faces (a wall standing 200 mm into a slab edge, a beam flush with a slab
  top). `clash_collision_many` finds them; they are reported as `clash_type` `collision`
  with the depth estimated from the bounding-box overlap, and kept only when deeper than
  the tolerance. It also reports overlapping wall corners in a self-check: pass
  `--no-collision` (config key `"collision": false`) there, or for speed on huge sets.
* What `distance` means depends on `clash_type`. For `protrusion` it is how far one solid
  sticks into the other. For `pierce` (a duct passing right through a beam) it is the
  length of the path through the pierced solid, so every through-penetration of a 300 mm
  beam reads about 0.300 m (observed on the sample model; not stated in the IfcOpenShell
  docs). Do not rank pierce and protrusion depths on one scale.
* Clearance results for pairs that are already hard clashes are dropped (one finding per
  pair). Pass `--keep-overlaps` to keep both.
* Duplicates are detected by bounding box, not by the clash engine. In issues JSON they have
  category `geometry`, like `model-health-check` H05. H05 is the check for one model; use
  `--mode duplicates` across a federation (double-loaded links). Pass only one of them to
  `qaqc-report` for the same model.

## Config file (several named tests)

```json
{
  "schema": "bim-skills/clash-config@1",
  "defaults": {"tolerance": 0.01},
  "tests": [
    {"name": "STR x HVAC", "mode": "intersection",
     "a": {"query": "IfcBeam, IfcColumn, IfcSlab", "models": ["*STR*"]},
     "b": {"query": "IfcDuctSegment", "models": ["*MEP*"]},
     "severity": "major", "labels": ["STR", "HVAC"]},
    {"name": "Duplicates", "mode": "duplicates", "a": "IfcElement"}
  ]
}
```

`a`/`b` are either a selector string or `{"query", "models", "schemas"}`. Per-test keys:
`name` (unique), `mode`, `tolerance`, `clearance`, `dup_tolerance` (metres), `collision`,
`include_spaces`, `severity`, `labels`, `enabled`, `description`. Other keys are an input
error unless they start with `_`. A ready-made matrix lives in the `clash-matrix` skill
(`assets/clash-matrix.json`).

## Output

* `--format table` (default): one line per clash plus a count per test.
* `--format json`: raw results with `p1`, `p2`, `distance`, `clash_type`
  (`protrusion`, `pierce`, `collision`, `clearance`, `duplicate`) and a stable `key`
  (hash of test name, model file names and GUIDs) to track the same clash across runs. A
  revision or date at the end of the file name (`STR_v2.ifc`, `STR-P03.ifc`,
  `STR_2026-12-01.ifc`) is left out; any other rename of a model changes its keys.
* `--format issues`: bim-skills issues JSON (`bim-skills/issues@1`). `location` is the
  midpoint of `p1`/`p2` in metres, `data.distance` is the depth (intersection) or the
  measured gap (clearance). A top-level `coverage` list gives, per test, the elements
  selected, the elements tested and the first 50 that produced no shape. Feed it to
  `clash-triage`, then to BCF.
* Every test logs `tested M of N selected element(s)` on stderr. When M < N the missing
  elements (named in the log) were not checked: "no clash" is not proven for them. Fix
  their geometry (`model-health-check` H13) or check them by eye. A test with a whole set
  without shapes is left out of `coverage`, so the tracker does not close its rows.

## Workflow

Run `federation_check.py`, then duplicates per model, then the matrix (`--config`) with the
BEP tolerances. Triage, publishing and the meeting follow `clash-triage` and
`coordination-meeting`.

## Limits

* Geometry only: no time (4D sequencing, temporary works over time), no point clouds, no
  check of design intent (an agreed opening or sleeve still clashes until modelled).
* Only elements that triangulate are tested (see Output); broken BReps are skipped.
* Curved MEP is faceted by the mesher, so round ducts and pipes are polygons. Keep hard
  tolerances and clearances at a few mm or more for round services; the chord error
  depends on the mesher deflection and is not measured here (check one known pipe).
* Duplicates compare bounding boxes of the same class: two different shapes in the same
  box are reported, and the same shape exported as two classes is not.
* No georeferencing is applied and no misaligned model is moved; `federation_check.py`
  only reports. Its extents come from placements, not shapes.
* Speed: geometry generation dominates. The iterator uses all but one CPU core; on
  federations of several hundred MB, narrow the queries or split per storey or zone. No
  ceiling was measured on large models.

## Pitfalls

* Beam-column and wall-slab joints in a structural model are connections, not clashes.
  Never run "everything against everything" in one discipline model; clash discipline
  sets against each other.
* Modelled insulation overlaps its host duct or pipe by design. Exclude it with the
  query, or clash the host only.
* Identical solids are not an intersection for IfcOpenShell: find copies with
  `--mode duplicates`, not with a hard test.
* Distances and locations are in metres whatever the IFC length unit; do not rescale them.
* Other engines (IFClite, ifcnext MCP, ACC Model Coordination through `aps-api`) can
  cross-check counts on large federations: see the data `ifc` skill,
  `references/ifc-engines.md`.

## Verify

`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py <repo>/examples/sample-model.ifc --a IfcBeam --b IfcDuctSegment`
reports one pierce clash (0.300 m) between `BEA-300x500-01` and `DUC-400x300-01`, and
`--mode duplicates` reports the duplicated column `COL-300x300-01`.
`federation_check.py` on the sample and a copy of it prints `OK` with two `Not compared`
lines (the sample has no grid and no map conversion).
