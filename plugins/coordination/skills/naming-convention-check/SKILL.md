---
name: naming-convention-check
description: "Checks names in IFC models against project naming rules - element, type, storey and space names by IFC class with regular expressions, uniqueness, and the ISO 19650 information-container file name - and reports violations as a table, JSON or bim-skills issues JSON. Use when the user asks to check naming conventions, BEP naming compliance, file naming, type naming, or room/level names in an .ifc model. Not for defining or generating ISO 19650 container names and field codes (naming-convention)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Naming convention check

Naming rules live in the BIM Execution Plan (BEP). This skill turns them into a JSON
rules file and checks a model against it.

## Run it

From this skill folder:

```bash
uv run scripts/check_names.py model.ifc --rules assets/naming-rules.json
uv run scripts/check_names.py model.ifc --rules rules.json --report-unmatched
uv run scripts/check_names.py model.ifc --rules rules.json --format issues -o naming-issues.json
```

Exit `0` = compliant, `1` = violations or nothing checked, `2` = bad input or invalid
rules file (also an `ifc_class` that is not an IFC class, such as `IfcWal`). A rule that
matches no entity is warned about on stderr. Issues carry a stable `data.key` (check
kind, rule class and GlobalId; for duplicates the shared name).

## Rules file

Start from [assets/naming-rules.json](assets/naming-rules.json).

```json
{
  "name": "Project naming rules v1",
  "file_name": {"pattern": "^...$", "description": "ISO 19650-2 container name"},
  "rules": [
    {"ifc_class": "IfcWallType", "pattern": "^WAL-(EXT|INT)-\\d{3}$"},
    {"ifc_class": "IfcWall", "pattern": "^WAL-(EXT|INT)-\\d{3}-\\d{2}$",
     "description": "WAL-<EXT|INT>-<thickness mm>-<nn>", "severity": "minor", "unique": false}
  ]
}
```

| Key | Meaning |
|---|---|
| `ifc_class` | IFC class; subclasses match too unless `"include_subtypes": false` |
| `pattern` | Python regex, must match the **whole** name |
| `description` | human-readable form, shown as "expected" in the report |
| `severity` | `critical`, `major`, `minor` (default) or `info` |
| `unique` | flag names used by more than one entity of this rule |
| `file_name` | optional rule for the model file name (without extension) |

The **first** matching rule wins: list `IfcWallType` before `IfcWall`, and
`IfcWallStandardCase` (IFC2X3) before `IfcWall`. Entities without a rule are not
checked; `--report-unmatched` lists their classes so gaps in the rules are visible.

## Writing rules from a BEP

1. Collect the naming table from the BEP (file names, types, rooms, levels, views).
2. Convert each field to a regex token: fixed codes become alternations
   (`(EXT|INT)`), numbers become `\d{n}`, free text becomes `[A-Za-z0-9 ]+`.
3. Test each regex on a handful of real names before running the full check.
4. For ISO 19650-2 container names (UK National Annex form), the template pattern is
   `Project-Originator-Volume-Level-Type-Role-Number`. Use the `naming-convention`
   skill in `management` for the field codes.

## Interpreting results

- Many violations from one class usually mean one wrong exporter mapping (for example
  Revit exports `Family:Type:ID` as Name). Report the pattern, not 500 rows.
- Revit's default IFC Name is `Family Name:Type Name:Element ID`; if the BEP expects
  a different name, the exporter needs a parameter mapping or `IfcName` parameter.
- Spaces: Revit exports the Room Number to `IfcSpace.Name` and the Room Name to
  `LongName`, so a rule like `^\d{3}$` on `IfcSpace` checks room numbers. This script checks `Name` only; check room names
  (`LongName`) with an IDS attribute facet (`ids-validation`) if the BEP needs it.
- The template's file-name pattern uses the UK NA field lengths (originator 3-6
  characters) owned by the `naming-convention` skill; change both together.
- Duplicate names of instances are often acceptable (e.g. many identical doors). Use
  `unique` only where the BEP demands it (rooms, columns with grid marks, equipment tags).
