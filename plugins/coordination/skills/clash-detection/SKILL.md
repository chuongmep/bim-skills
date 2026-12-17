---
name: clash-detection
description: "Run clash detection on IFC models with IfcOpenShell - hard (intersection) clashes, clearance (soft) clashes and duplicate elements, within one model or across federated discipline models. Outputs a table, raw JSON or bim-skills issues JSON for triage and BCF. Use when the user asks to find clashes, collisions, interferences, overlaps or duplicates in .ifc files, to check MEP against structure, to federate models, or to run a clash matrix without Navisworks. Not for Navisworks Clash Detective or NWD/NWC files (navisworks-clash), planning which tests and tolerances to use (clash-matrix), or grouping and assigning results (clash-triage)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Clash detection (IFC)

`scripts/ifc_clash.py` federates one or more IFC files, builds a triangulated geometry
tree and runs one or more clash tests. It needs `uv` (dependencies install on first run)
and pins `ifcopenshell>=0.8.4,<0.9`: the 0.9 release changed the geometry-tree backend
and its clash API is not available yet.

## Quick start

```bash
# Hard clashes between beams and ducts (one or several files)
uv run scripts/ifc_clash.py STR.ifc MEP.ifc --a "IfcBeam, IfcColumn" --b "IfcDuctSegment, IfcPipeSegment"

# Clearance: ducts closer than 50 mm to slabs
uv run scripts/ifc_clash.py STR.ifc MEP.ifc --mode clearance --clearance 0.05 --a IfcDuctSegment --b IfcSlab

# Duplicates (copy/paste, double-loaded links)
uv run scripts/ifc_clash.py ARC.ifc --mode duplicates

# Whole clash matrix from a config file, as issues JSON for triage/BCF
uv run scripts/ifc_clash.py *.ifc --config clash-matrix.json --format issues --output clashes.json
```

PowerShell does not expand `*.ifc` for native programs: list the files
(`ARC.ifc STR.ifc MEP.ifc`) or use `(Get-ChildItem *.ifc).FullName`.

Exit code `0` = no clashes, `1` = clashes found or every test skipped (nothing checked),
`2` = bad input (also a class name no loaded schema declares, e.g. `IfcWal`). Progress
goes to stderr.

## Choosing the sets

* `--a` / `--b` are IfcOpenShell selector queries: a comma-separated list of classes
  (`"IfcBeam, IfcColumn"`), optionally with filters (`'IfcWall, Name="WAL-EXT-200-01"'`,
  `"IfcPipeSegment, Pset_PipeSegmentTypeCommon.Reference=DRAINAGE"`). Classes include
  subclasses.
* `--a-models` / `--b-models` restrict a set to model files whose **file name** matches a
  glob (`"*MEP*"`). This is how you clash discipline against discipline when both models
  contain similar classes.
* Without `--b` the A set is checked against itself. Each pair is reported once, also when
  the A and B sets overlap (`--a IfcElement --b IfcBeam`).
* A test whose model globs or query match nothing is logged as `skipped` on stderr; when
  every test is skipped the run warns and exits 1.
* `IfcOpeningElement`, `IfcSpace`, `IfcVirtualElement`, `IfcAnnotation` and `IfcGrid` are
  always excluded, as are elements without a representation.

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
  This is the "touching/collision" test that Navisworks and Solibri users expect next to
  hard and clearance.
* Clearance results for pairs that are already hard clashes are dropped (one finding per
  pair). Pass `--keep-overlaps` to keep both.
* Duplicates are detected by bounding box, not by the clash engine: two identical solids
  are not reported as an intersection by IfcOpenShell. In issues JSON they have category
  `geometry`, like `model-health-check` H05. H05 is the check for one model; use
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

`a`/`b` are either a selector string or `{"query", "models"}`. Per-test keys: `mode`,
`tolerance`, `clearance`, `dup_tolerance`, `collision`, `severity`, `labels`, `enabled`. A ready-made
matrix lives in the `clash-matrix` skill (`assets/clash-matrix.json`).

## Output

* `--format table` (default): one line per clash plus a count per test.
* `--format json`: raw results with `p1`, `p2`, `distance`, `clash_type`
  (`protrusion`, `pierce`, `collision`, `clearance`, `duplicate`) and a stable `key`
  (hash of test name + GUIDs) to track the same clash across runs.
* `--format issues`: bim-skills issues JSON (`bim-skills/issues@1`). `location` is the
  midpoint of `p1`/`p2` in metres, `data.distance` is the penetration depth (intersection)
  or the measured gap (clearance). Feed it to `clash-triage`, then to BCF.

## Workflow

1. Check the models first: same coordinates and units (`ifc`/`model-health-check`
   if available). Clashes between models that are not aligned are meaningless.
2. Start with a self-check per discipline (`--mode duplicates`), fix duplicates.
3. Run the matrix (`--config`) with project tolerances from the BEP.
4. Triage (`clash-triage` skill): group, assign, set severity.
5. Publish as BCF for the authoring teams; review in the coordination meeting.

## Pitfalls

* Coordinates: IFC from different tools may use different base points. Compare a known
  element (a grid intersection or a column) in each model before trusting results.
* Beam-column and wall-slab joints in the structural model are connections, not
  clashes. Do not run "everything against everything" in one discipline model; clash
  discipline sets against each other.
* Insulation, sleeves and openings: modelled insulation overlaps its host duct or pipe by
  design. Exclude it with the query, or clash the host only.
* Large models: geometry generation dominates run time and only the selected elements
  are triangulated. Narrow the queries, and split very large federations into per-storey
  or per-zone exports.
* Report every number in metres. The script works in SI metres regardless of the IFC length unit.

## Other engines

* **IFClite**: `ifc-lite clash model.ifc --matrix --bcf clashes.bcfzip` runs a matrix and
  writes BCF directly; `ifc-lite merge arch.ifc str.ifc mep.ifc --out fed.ifc` federates
  (command syntax unverified: check `ifc-lite --help` of your version).
* **Autodesk Construction Cloud (ACC) Model Coordination**: runs automatic clash
  detection on models published to ACC; read results through the APS API (see
  `aps-api`, `references/forma-acc.md`).
* **ifcnext**: the `ifc_clash` MCP tool (hard overlaps, clearance, duplicates, with `a`/`b`
  selections) when the ifcnext MCP server is connected.

Use them to cross-check counts from this script on large federations; see the data
`ifc` skill, `references/ifc-engines.md`.

## Verify

`uv run scripts/ifc_clash.py <repo>/examples/sample-model.ifc --a IfcBeam --b IfcDuctSegment`
reports one pierce clash (0.300 m) between `BEA-300x500-01` and `DUC-400x300-01`, and
`--mode duplicates` reports the duplicated column `COL-300x300-01`.
