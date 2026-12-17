---
name: naming-convention
description: "Validates and generates ISO 19650 information container names (for example PRJ1-ABC-ZZ-01-DR-A-0001) using the field structure of the UK National Annex - project, originator, volume/system, level/location, type, role, number - plus status/suitability and revision codes. Field code lists are configurable per project. Use when the user asks to check file names, drawing numbers, document numbering, a naming convention or naming standard, a document register, or to create the next drawing or model number, or to check status and revision codes in a document register. Not for element, type, level or room names inside an IFC model (see naming-convention-check)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# ISO 19650 naming convention

ISO 19650-2 requires unique IDs for information containers built from agreed fields
(set in the project information standard, clause 5.1.4) but does not define the fields. The
most widely used scheme is the **UK National Annex** to BS EN ISO 19650-2:

```
PRJ1 - ABC - ZZ - 01 - DR - A - 0001
 |      |     |    |    |    |    `-- number (sequential)
 |      |     |    |    |    `------- role
 |      |     |    |    `------------ type
 |      |     |    `----------------- level / location
 |      |     `---------------------- volume / system
 |      `---------------------------- originator
 `----------------------------------- project
```

Status/suitability (S0-S7, A, B, CR) and revision (P01, C01) are **metadata** on the
container, not part of the name; their meanings are in `iso-19650`. Field codes:
[references/uk-na-fields.md](references/uk-na-fields.md).

## Validate names

```bash
uv run scripts/iso19650_name.py validate PRJ1-ABC-ZZ-01-DR-A-0001
uv run scripts/iso19650_name.py validate --file register.txt --format csv > naming-report.csv
uv run scripts/iso19650_name.py --config my-project.json validate --file register.txt
```

Known file extensions (`.pdf`, `.ifc`, `.rvt` ..., list `extensions` in the config) are
ignored; anything else after a dot, such as `.P01`, makes the name invalid. Exit code 1 if
any name is invalid.
To check every file in a folder, list it first:

```bash
ls exports/ > register.txt
# PowerShell: Get-ChildItem exports -Name | Out-File -Encoding utf8 register.txt
```

Name lists and registers may be UTF-8 (with or without BOM), UTF-16 with a BOM or cp1252.

## Check a document register (status and revision)

```bash
uv run scripts/iso19650_name.py validate --register register.csv \
    --name-col container_name --status-col status --revision-col revision --format csv
```

Each row's name, status code and revision code are checked, and the pair must fit
(`status_rules` in the config; UK NA defaults): S0 with WIP versions (`P01.01`),
S1-S4/S6/S7 with preliminary revisions (`P01`), A1..An and CR with contractual revisions
(`C01`), B1..Bn with preliminary revisions. S5 and unknown codes are rejected.

## Generate the next number

```bash
uv run scripts/iso19650_name.py next --project PRJ1 --originator ABC --volume ZZ \
    --level 01 --type DR --role A --existing register.txt
# -> PRJ1-ABC-ZZ-01-DR-A-0008
```

The script keeps the number width already used for that prefix.

## Adapting to a project

Copy [assets/naming-config.json](assets/naming-config.json), then:

* set `pattern` for free fields (project, originator, volume, level);
* replace `codes` lists with the project's agreed lists (an allowed list is stricter
  and catches typos);
* change `delimiter` or add/remove fields for non-UK schemes (the last field is always
  treated as the sequential number by `next`).

## Checking names in other places

* Revit sheets/views and model file names: export lists from Revit and run
  `validate --file`. Names of elements, types, levels and rooms inside a model are
  checked by `naming-convention-check`.
* CDE: most platforms can export a document register to CSV; pass the name column.

## Pitfalls

* Appending status or revision to the name (`...-0001-S2-P01`, `...-0001.P01`): both are
  metadata, so the name fails validation; keep them in register columns.
* Using S5: it is withdrawn in the current UK National Annex and the script rejects it.
* Patterns alone let typos through (`ABD` for `ABC`); load the project's agreed code
  lists into `codes`.
* Mixed number widths (`0008` and `008`) for one prefix; `next` keeps the width already
  used, so fix stray widths in the register first.
* Assuming the UK NA fields: many national and company standards change the field order,
  delimiter or code lists, so confirm the project's information standard first.

## Related skills

`midp-tidp` (registers), `iso-19650` (status codes and CDE states), `bep-builder`.
