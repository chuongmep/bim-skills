---
name: parameter-completeness
description: "Measures information completeness of IFC models against a JSON requirements list (per IFC class - required attributes, Pset properties on the occurrence or type, classification codes, optional allowed values and regex patterns), reporting percent filled per class and per field plus a gap list or bim-skills issues JSON. Use when the user asks how complete the data in a model is, to check LOD/LOIN or EIR/AIR property requirements, classification coverage (Uniclass, OmniClass), or which elements are missing parameters. Not for .ids files (ids-validation, ids-authoring), COBie deliverables (cobie-handover) or naming rules (naming-convention-check)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Parameter completeness

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Answers "how much of the required information is filled in?" with percentages a
project manager can track, plus the exact elements that are missing data.

Use this when you need a fast, editable checklist. When the appointing party issues an
IDS file, use `ids-validation` instead - IDS is the formal, exchangeable equivalent.

## Run it

From this skill folder:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/parameter-completeness/scripts/check_completeness.py model.ifc --requirements assets/requirements.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/parameter-completeness/scripts/check_completeness.py model.ifc --requirements req.json --format json -o completeness.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/parameter-completeness/scripts/check_completeness.py model.ifc --requirements req.json --format issues -o completeness-issues.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/parameter-completeness/scripts/check_completeness.py model.ifc --requirements req.json --min-percent 95   # gate
```

Exit `0` = all requirements met (or overall % reaches `--min-percent`), `1` = gaps or
nothing checked, `2` = bad input. The gate uses the exact value: 2499 of 2500 prints
99.9 % and fails `--min-percent 100`. A class name that is in no IFC schema (`IfcWal`) or an
unknown key in the requirements file (`alowed`) exits 2; a class from another schema or with no elements is reported on stderr, and a run with zero
checks fails even with `--min-percent`, so a typo cannot pass a QA gate.

## Requirements file

Start from [assets/requirements.json](assets/requirements.json):

```json
{
  "name": "LOIN - Stage 4",
  "requirements": [
    {
      "ifc_class": "IfcWall",
      "attributes": ["Name"],
      "classification": {"system": "Uniclass", "pattern": "^Pr_"},
      "properties": [
        {"pset": "Pset_WallCommon", "name": "FireRating", "allowed": ["REI 60", "REI 120"]},
        {"pset": "Pset_WallCommon", "name": "IsExternal", "level": "occurrence"},
        {"pset": "Qto_WallBaseQuantities", "name": "NetVolume", "min": 0.01},
        {"pset": "CPset_Project", "name": "AssetCode", "pattern": "^[A-Z]{2}\\d{4}$"}
      ]
    }
  ]
}
```

- `ifc_class` includes subclasses (`IfcWall` covers `IfcWallStandardCase`).
- `attributes` are direct IFC attributes (`Name`, `Description`, `ObjectType`, `Tag`,
  `LongName` on spaces).
- `properties` read property sets **and** quantity sets, with type inheritance: a value
  on the type counts for every occurrence. `"level": "occurrence"` counts only values on
  the element itself, `"level": "type"` only values on its type (default `any`).
- `classification` checks for a classification reference (on the element or its type)
  from a system whose name contains `system`, with a code matching `pattern` (both
  optional). Every EIR asks for one; this is where Uniclass or OmniClass coverage is
  measured.
- Empty strings and `None` count as missing. `allowed` and `pattern` also validate
  the value; `min`/`max` check numbers. Quantities are converted to SI (m, m2, m3, kg)
  with the file's own unit for their kind before the range check.

## Building requirements from a LOIN table

1. Take the LOIN / property matrix from the EIR or BEP for the current stage.
2. Map each row to an IFC class and a `Pset_*`/`Qto_*` property. Prefer the standard
   buildingSMART property sets; put project-specific data in one agreed custom set
   (`CPset_Project` or a project prefix; the rule lives in `ifc`), never in `Pset_` names
   you invent.
3. Add `allowed` lists only where values come from a controlled vocabulary.
4. Run on the latest model and share the per-class table.

## Reporting

- Lead with the overall % and the worst three fields (lowest "filled" percentage).
- Group gaps by field, not by element: "FireRating missing on 37 of 120 walls,
  mostly on Level 03" is actionable; 37 rows are not.
- Track the overall % per submission to show progress.

## Limits

* Presence and simple value rules only: no data-type check (`IfcLabel` vs `IfcText`), no
  check that a value is true, no relations or geometry. For contractual checks use IDS
  (`ids-validation`).
* Property values other than `Qto_*` quantities are not unit-converted.
* Not a COBie check: COBie sheets (Contact, Facility, Zone, System, ...) are built and
  checked in `cobie-handover`.
* The percentage depends on the requirements file; it is not comparable between
  projects or between two versions of the file. A quantity's own Unit wins over the
  project unit for its kind (as in `quantity-takeoff`); an attribute name that is not an
  IFC attribute of the class is an input error, not a silent 0 %.

## Pitfalls

- Placeholders such as `-`, `TBC` or `n/a` are not empty, so they count as filled. Add
  an `allowed` list or a `pattern` to fields where people type placeholders.
- A value on the type counts for every occurrence: one filled type parameter can lift a
  field to 100 %. When the BEP wants the value per occurrence, set
  `"level": "occurrence"`.
- Property values (U-value, thickness in a custom Pset) are compared as stored, not
  converted like quantities. State their unit in the requirement, or use an IDS range
  (`ids-authoring`), where values are SI.
- A class from another schema or with no elements is only reported on stderr; read it
  before quoting a percentage.
- IDS validation and this check often flag the same missing property. Pass only one of
  them to `qaqc-report`.
