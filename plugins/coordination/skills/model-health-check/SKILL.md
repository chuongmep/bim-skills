---
name: model-health-check
description: "Runs a structural health check on IFC models (BIM model audit) - schema validity, units, georeferencing, duplicate GlobalIds, elements outside the spatial structure, duplicated/overlapping elements, missing geometry, untyped elements, IfcBuildingElementProxy usage, unnamed elements, empty storeys, geometry far from the origin and shapes that fail to triangulate - and outputs a table, JSON or bim-skills issues JSON. Use when the user asks to audit, health-check, sanity-check or \"QA\" an .ifc file, before model submission or federation, or when a model behaves oddly in a viewer or coordination tool. Not for native Revit .rvt model health (revit-model-health), clash runs (clash-detection) or property requirements (ids-validation, parameter-completeness)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Model health check

Answers "is this IFC model fit to be used by others?" before anyone looks at content.
Run it first on every incoming or outgoing model; the data checks (IDS, naming,
completeness) are only meaningful on a healthy model.

## Run it

From this skill folder:

```bash
uv run scripts/model_health.py model.ifc                         # readable table
uv run scripts/model_health.py model.ifc --format issues -o health-issues.json
uv run scripts/model_health.py model.ifc --format json -o health.json
uv run scripts/model_health.py model.ifc --no-geometry           # large models: skip H05, H12, H13
uv run scripts/model_health.py model.ifc --no-validate           # skip schema validation (H11)
uv run scripts/model_health.py model.ifc --tolerance 0.005       # duplicate tolerance in m
```

Exit code `0` = only info findings, `1` = findings, `2` = cannot read the input. Every
issue has a stable `data.key` (check id + element GlobalIds), so BCF topics and tracker
rows follow the finding across runs.
`--format issues` produces `bim-skills/issues@1`, which `qaqc-report` merges into the
final report and the `bcf-workflow` skill can turn into BCF topics.

## What it checks

| ID | Check | Severity | Typical cause |
|---|---|---|---|
| H01 | Project length unit assigned | critical | broken exporter, hand-written IFC |
| H02 | Georeferencing: IfcMapConversion to an IfcProjectedCRS passes; site lat/long only is `info` (approximate, Revit always writes it); lat/long 0,0 or nothing fails | minor | survey point/shared coordinates not exported |
| H03 | Unique GlobalIds | critical | copy-pasted files merged, exporter bug |
| H04 | Every physical element contained in a storey/space | major | "Export only elements visible in view", elements hosted to nothing |
| H05 | No two same-class elements whose bounding boxes match within `--tolerance` | major | duplicated copies, linked file exported twice |
| H06 | Physical elements have geometry (assemblies whose parts have geometry are skipped) | minor | exporter filters, empty families |
| H07 | Physical elements have a type object (same skip for assemblies) | minor | in-place families, generic exporters |
| H08 | No IfcBuildingElementProxy | minor | unmapped categories in the export setup |
| H09 | Physical elements have a Name | minor | exporter mapping |
| H10 | Storeys are not empty | info | unused levels exported as storeys |
| H11 | File valid against the schema (`ifcopenshell.validate`, first 50 errors) | major | exporter bug, hand or script edits |
| H12 | No geometry further than `--max-distance` (10 km) from 0,0,0 | minor | map coordinates in placements instead of georeferencing |
| H13 | A representation produces a shape | minor | broken BRep, unsupported geometry, silently dropped by viewers |

Rationale, false positives and fixes per check: [references/check-catalogue.md](references/check-catalogue.md).

## Workflow

1. Run with the default table output and read the summary line (schema, element
   counts). Wrong schema or a tiny element count usually means the wrong file or a
   broken export: stop and tell the user.
2. Look at critical and major findings first. Explain each in authoring-tool terms
   (Revit, Archicad, Tekla) using the catalogue, not just IFC terms.
3. For a deliverable, write `--format issues` and pass it to `qaqc-report`.
4. Re-run after fixes and compare counts.

## Judgement calls

- H05 compares world bounding boxes, so it also catches *different* elements that
  occupy the same box (e.g. a beam modelled twice in two disciplines). Check names
  and GlobalIds before calling them duplicates. H05 is the duplicate check for one
  model; `clash-detection --mode duplicates` is for federations (a link loaded twice).
  Both write category `geometry`; pass only one of them per model to `qaqc-report`.
  Their tolerances differ on purpose: H05 uses 10 mm to catch copies nudged by a few
  millimetres in one model, the federation check 1 mm because a double-loaded link is
  an exact copy. Set `--tolerance 0.001` here if you need the two to agree.
- H07 is noise for some deliverables (e.g. survey models). Say so instead of
  inflating the issue list; drop the finding from the report if the BEP does not
  require types.
- H04 follows aggregates, nests and door/window fills, so stair flights and windows
  are not reported when their host is contained.
- Geometry (H05, H12, H13) is the slow part. On models over ~200 MB start with
  `--no-geometry`; H11 also reads every entity (`--no-validate` to skip it).

## Going further

For per-element queries use `ifcopenshell` directly:

```python
import ifcopenshell, ifcopenshell.util.element as uel

m = ifcopenshell.open("model.ifc")
orphans = [e for e in m.by_type("IfcElement") if uel.get_container(e) is None]
```

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
