---
name: naming-convention-check
description: "Checks names in IFC models against project naming rules - element, type, storey and space names by IFC class with regular expressions, uniqueness, and the ISO 19650 information-container file name - and reports violations as a table, JSON or bim-skills issues JSON. Use when the user asks to check naming conventions, BEP naming compliance, file naming, type naming, or room/level names in an .ifc model. Not for defining or generating ISO 19650 container names and field codes (naming-convention)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Naming convention check

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Naming rules live in the BIM Execution Plan (BEP). This skill turns them into a JSON
rules file and checks a model against it.

## Run it

From this skill folder:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/naming-convention-check/scripts/check_names.py model.ifc --rules assets/naming-rules.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/naming-convention-check/scripts/check_names.py model.ifc --rules rules.json --report-unmatched
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/naming-convention-check/scripts/check_names.py model.ifc --rules rules.json --format issues -o naming-issues.json
```

Exit `0` = compliant, `1` = violations or nothing checked, `2` = bad input or invalid
rules file (also an `ifc_class` that is not an IFC class, such as `IfcWal`, or an unknown
key such as `atribute`; `comment` and `note` are free). A rule that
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
| `attribute` | attribute to check: `Name` (default), `LongName`, `ObjectType`, `Tag`, `Description` |
| `file_name` | optional rule for the model file name (without extension) |

The **first** matching rule wins (see Pitfalls). Entities without a rule are not
checked; `--report-unmatched` lists their classes so gaps in the rules are visible.

## Writing rules from a BEP

1. Collect the naming table from the BEP (file names, types, rooms, levels, views).
2. Convert each field to a regex token: fixed codes become alternations
   (`(EXT|INT)`), numbers become `\d{n}`, free text becomes `[A-Za-z0-9 ]+`.
3. Regex proves the shape, not the meaning: `ABC` passes as an originator code even if no
   such company is appointed. For fields with a register (originator, role, volume),
   write the agreed codes as an alternation (`(ABC|DEF|GHI)`), not `[A-Z]{3}`.
4. Test each regex on a handful of real names before running the full check.
5. For ISO 19650-2 container names (UK National Annex form), the template pattern is
   `Project-Originator-Volume-Level-Type-Role-Number`. Use the `naming-convention`
   skill in `management` for the field codes.

## Limits

* Only names inside one IFC file and that file's own name. It does not check sheet,
  view or document names in the CDE, container metadata (status, revision) or the
  names of files it was not given (`transmittal` checks an issue folder).
* The first matching rule wins per entity, so one entity is checked against one pattern
  on one attribute per run.
* A regex cannot tell whether a code is registered or a number is the right one.

## Pitfalls

- Revit's default IFC Name is `Family Name:Type Name:Element ID`, so one class fails
  hundreds of times. Report it as one exporter mapping fix (parameter mapping or an
  `IfcName` parameter), not as 500 rows.
- Rule order matters: the first matching rule wins and subclasses match, so an `IfcWall`
  rule listed before an `IfcWallStandardCase` (IFC2X3) rule swallows those walls. List
  specific classes first.
- Revit exports the Room Number to `IfcSpace.Name` and the Room Name to `LongName`. Add a
  second `IfcSpace` rule with `"attribute": "LongName"` for room names (the first
  matching rule per entity wins, so put it in its own rules file or run twice).
- The template's file-name pattern uses the UK National Annex field lengths (originator
  3-6 characters) owned by `naming-convention`; change both together.
- Identical instance names are often fine (many identical doors). Set `unique` only where
  the BEP demands it (rooms, columns with grid marks, equipment tags).
