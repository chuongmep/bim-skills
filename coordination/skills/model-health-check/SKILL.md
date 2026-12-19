---
name: model-health-check
description: "Runs a technical integrity check on IFC models (BIM model audit) - exporter and MVD from the header, schema validity, units, georeferencing, duplicate GlobalIds, elements outside the spatial structure, duplicated/overlapping elements, missing geometry, untyped elements, IfcBuildingElementProxy usage, unnamed elements, empty or duplicated storeys, missing site or building, geometry far from the origin and shapes that fail to triangulate - and outputs a table, JSON or bim-skills issues JSON. Use when the user asks to audit, health-check, sanity-check or \"QA\" an .ifc file, before model submission or federation, or when a model behaves oddly in a viewer or coordination tool. Not for native Revit .rvt model health (revit-model-health), clash runs (clash-detection) or property requirements (ids-validation, parameter-completeness)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Model health check

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Answers "is this IFC model fit to be used by others?" before anyone looks at content.
Run it first on every incoming or outgoing model; the data checks (IDS, naming,
completeness) are only meaningful on a healthy model.

## Run it

From this skill folder:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc                         # readable table
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --format issues -o health-issues.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --format json -o health.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --no-geometry           # large models: skip H05, H12, H13
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --no-validate           # skip schema validation (H11)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --tolerance 0.005       # duplicate tolerance in m
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py model.ifc --group-by-class --format issues -o health-issues.json
```

`--group-by-class` turns the per-element checks (H04, H06-H09, H13) into one finding per
IFC class with `data.count`: "214 x IfcFurniture have no type" instead of 214 rows. Use
it for reports to people and for `qaqc-report`.

Exit code `0` = only info findings, `1` = findings, `2` = cannot read the input. Every
issue has a stable `data.key` (check id + element GlobalIds), so BCF topics and tracker
rows follow the finding across runs.
`--format issues` produces `bim-skills/issues@1`, which `qaqc-report` merges into the
final report and the `bcf-workflow` skill can turn into BCF topics.

## What it checks

| ID | Check | Severity | Typical cause |
|---|---|---|---|
| H01 | Project length unit assigned | critical | broken exporter, hand-written IFC |
| H02 | Georeferencing: IfcMapConversion/IfcRigidOperation to an IfcProjectedCRS or IfcGeographicCRS passes; IFC2X3 accepts both ePSet_ and ePset_; site lat/long only is `info` (approximate, Revit always writes it); lat/long 0,0 or nothing fails | minor | survey point/shared coordinates not exported |
| H03 | Unique GlobalIds | critical | copy-pasted files merged, exporter bug |
| H04 | Every physical element contained in a storey/space (follows aggregates, nests and door/window fills) | major | "Export only elements visible in view", elements hosted to nothing |
| H05 | No two same-class elements whose bounding boxes match within `--tolerance` | major | duplicated copies, linked file exported twice |
| H06 | Physical elements have geometry (assemblies whose parts have geometry are skipped) | minor | exporter filters, empty families |
| H07 | Physical elements have a type object (same skip for assemblies) | minor | in-place families, generic exporters |
| H08 | No IfcBuildingElementProxy | minor | unmapped categories in the export setup |
| H09 | Physical elements have a Name | minor | exporter mapping |
| H10 | Storeys are not empty | info | unused levels exported as storeys |
| H11 | File valid against the schema (`ifcopenshell.validate`, first 50 errors) | major | exporter bug, hand or script edits |
| H12 | No geometry further than `--max-distance` (10 km) from 0,0,0 | minor | map coordinates in placements instead of georeferencing |
| H13 | A representation produces a shape | minor | broken BRep, unsupported geometry, silently dropped by viewers |
| H14 | Storeys, per `IfcBuilding`: no duplicate names, no two at the same elevation, every storey has an elevation | minor | unused or copied levels exported as storeys |
| H15 | IfcSite and IfcBuilding exist; model context has TrueNorth (missing north is `info`) | minor | hand-built or partial exports |

Rationale, false positives and fixes per check: [references/check-catalogue.md](references/check-catalogue.md).

## Workflow

1. Run with the default table output and read the header lines first: schema, MVD,
   originating application and exporter version. Most findings are exporter settings,
   and the fix depends on which exporter wrote the file. Wrong schema or a tiny element
   count usually means the wrong file or a broken export: stop and tell the user.
2. Look at critical and major findings first. Explain each in authoring-tool terms
   (Revit, Archicad, Tekla) using the catalogue, not just IFC terms.
3. For a deliverable, write `--format issues --group-by-class` and pass it to
   `qaqc-report`; also run the buildingSMART Validation Service on the file (H11 is
   schema-level only; see the catalogue).
4. Re-run after fixes and compare counts.

## Pitfalls

- H05 compares world bounding boxes, so it also flags *different* elements in the same
  box (a beam modelled by two disciplines). Check names and GlobalIds before calling
  them duplicates.
- H05 (one model, 10 mm) and `clash-detection --mode duplicates` (federation, 1 mm) both
  write category `geometry`: pass only one of them per model to `qaqc-report`. Set
  `--tolerance 0.001` here if the two must agree.
- H07 is noise for some deliverables (survey models). Drop it from the report when the
  BEP does not require types, instead of inflating the issue list.
- H02 `info` for site latitude/longitude only is not georeferencing: Revit always writes
  it. Only IfcMapConversion to an IfcProjectedCRS passes.
- Geometry (H05, H12, H13) and H11 are the slow parts. On models over ~200 MB start
  with `--no-geometry` and `--no-validate`. The skipped checks go into the issues JSON
  (`skipped_checks`) and `qaqc-report` prints them next to the score.

## Limits

* Technical integrity only: no check of content (property values, names, classification;
  use `ids-validation`, `naming-convention-check`, `parameter-completeness`) and no check
  that geometry is right (a 150 mm wall modelled as 200 mm passes).
* H11 uses `ifcopenshell.validate`: schema types and cardinalities, not the EXPRESS WHERE
  rules or the buildingSMART normative rules.
* H05 compares bounding boxes, so it misses copies that are slightly moved and flags
  different elements that share a box (Pitfalls).
* H13 depends on the IfcOpenShell geometry kernel: a shape another viewer draws can fail
  here, and the reverse.
* H14 and H15 read one model; alignment across models is `federation_check.py`
  (`clash-detection`).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
