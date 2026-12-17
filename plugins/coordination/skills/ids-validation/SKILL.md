---
name: ids-validation
description: "Validates IFC models against buildingSMART IDS (Information Delivery Specification, .ids) files with IfcTester and produces a console summary, JSON, HTML, BCF and bim-skills issues JSON. Use when the user has an .ids file or information requirements to check, asks whether a model meets the EIR/AIR/LOIN, wants an IDS compliance report, or needs to check that an .ids file itself is valid. Not for writing IDS files (ids-authoring) or JSON property checklists (parameter-completeness)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IDS validation

IDS 1.0 is the buildingSMART standard for machine-checkable information
requirements: *which* elements (applicability) must have *what* information
(requirements). This skill runs the check; to **write** an IDS, use the
`ids-authoring` skill from the `data` plugin.

## Run it

From this skill folder:

```bash
# 1. Check the IDS file itself against the official XSD (exit 1 if invalid)
uv run scripts/ids_validate.py requirements.ids --check-ids

# 2. Validate a model; summary on stdout, exit 1 if any specification fails
uv run scripts/ids_validate.py requirements.ids model.ifc

# 3. Everything a QA submission needs
uv run scripts/ids_validate.py requirements.ids model.ifc \
    --html ids-report.html --json ids-report.json --issues ids-issues.json --bcf ids-issues.bcf
```

| Option | Output |
|---|---|
| `--html` | IfcTester's HTML report, good for sharing with the author |
| `--json` | full IfcTester JSON (every applicable, passed and failed entity) |
| `--issues` | one `bim-skills/issues@1` issue per failing element with a stable `data.key` (specification + GlobalId), for `qaqc-report` and `bcf-workflow` |
| `--bcf` | IfcTester's BCF **2.1** with random topic GUIDs: fine for a one-off review in any BCF viewer (Solibri, BIMcollab, Bonsai), but the next round creates new topics. For tracked rounds use `--issues` and `bcf_tool.py from-issues` (`bcf-workflow`) |
| `--filter-version` | skip specifications whose `ifcVersion` does not match the model |

Exit codes: 0 all specifications pass (or the IDS is valid), 1 a specification fails (or
the IDS is invalid), 2 missing file or unreadable input. The script pins
`ifcopenshell`/`ifctester` `>=0.8.4,<0.9`: with 0.9.0 the `--html` and `--bcf` reporters
crashed (segmentation fault) in our runs.

Try it on the sample model in the bim-skills repository (`examples/sample-model.ifc`):
`uv run scripts/ids_validate.py assets/sample-requirements.ids <path>/sample-model.ifc`
finds the wall without `Pset_WallCommon.FireRating`.

## Reading results

- **Specification fails** when at least one applicable element fails a requirement,
  or when it is `required` (minOccurs 1) and nothing in the model is applicable.
- `optional` specifications only check elements that match the applicability.
- `prohibited` specifications fail when anything applies.
- The failure reason says what was wrong: missing property set, missing property,
  wrong data type, value outside the restriction.

## Workflow

1. Run `--check-ids` first. An invalid IDS gives misleading results.
2. Confirm the IFC schema matches the specifications' `ifcVersion` (`IFC2X3`, `IFC4`,
   `IFC4X3_ADD2`). A mismatch makes specifications fail or be skipped.
3. Run the validation and report per specification: pass rate and the first failing
   elements with GlobalIds.
4. Translate failures into authoring-tool actions. Example: "Pset_WallCommon.FireRating
   missing" means a Revit IFC export with *Export IFC common property sets* off, or the
   `FireRating` parameter left empty on the wall type.
5. For a deliverable, write `--issues` and build the report with `qaqc-report`.

## Pitfalls

- Data types are IFC types in capitals (`IFCLABEL`, `IFCBOOLEAN`, `IFCLENGTHMEASURE`).
  A Revit text parameter exported as `IfcText` fails an `IFCLABEL` requirement.
- IDS measure values are SI (200 mm is `0.2`) and the checker converts the model's values
  before comparing. Never rewrite the IDS in mm: if 0.2 m fails on a mm model, check the
  property's unit. Source: [IDS user manual, units](https://github.com/buildingSMART/IDS/blob/development/Documentation/UserManual/units.md).
- Booleans are uppercase `TRUE`/`FALSE`; lower case fails in conformant checkers even
  where IfcTester accepts it.
- Property facets match values on the element *and* inherited from its type, so a value
  on the type passes every occurrence.
- `--bcf` gives random topic GUIDs, so every round creates new topics. For tracked rounds
  write `--issues` and build the BCF with `bcf-workflow`.
- IfcTester loads the full model into memory; allow about 5-10x the file size.

## Other engines

The same IDS file runs in other checkers. Command-line alternatives: `ifcnext validate
model.ifc --rules requirements.ids` (ifcnext) and `ifc-lite ids model.ifc requirements.ids`
(IFClite); command syntax unverified, check each tool's `--help`. Use one to cross-check an unexpected result from IfcTester; see the data
`ifc` skill, `references/ifc-engines.md`.
