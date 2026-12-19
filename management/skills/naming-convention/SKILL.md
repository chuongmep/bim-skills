---
name: naming-convention
description: "Validates and generates ISO 19650 information container names (for example PRJ1-ABC-ZZ-01-DR-A-0001) using the field structure of the UK National Annex, in both the pre-2021 field set (project, originator, volume/system, level/location, type, role, number) and the 2021 field set (functional breakdown, spatial breakdown, form, discipline), plus status/suitability and revision codes and duplicate IDs. Field code lists are configurable per project; output as table, CSV, JSON or issues JSON. Use when the user asks to check file names, drawing numbers, document numbering, a naming convention or naming standard, a document register, duplicate container IDs, or to create the next drawing or model number, or to check status and revision codes in a document register. Not for element, type, level or room names inside an IFC model (see naming-convention-check) or the meaning of status codes and CDE states (see iso-19650)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# ISO 19650 naming convention

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

ISO 19650-2 requires unique IDs for information containers built from agreed fields
(set in the project information standard, clause 5.1.4) but does not define the fields. The
most widely used scheme is the **UK National Annex** (NA) to BS EN ISO 19650-2:

```
PRJ1 - ABC - ZZ - 01 - DR - A - 0001
 |      |     |    |    |    |    `-- number (sequential, zero-padded)
 |      |     |    |    |    `------- role            (2021: discipline)
 |      |     |    |    `------------ type            (2021: form)
 |      |     |    `----------------- level/location  (2021: spatial breakdown)
 |      |     `---------------------- volume/system   (2021: functional breakdown)
 |      `---------------------------- originator
 `----------------------------------- project
```

Status/suitability (S0-S7, A, B, CR) and revision (P01, C01) are **metadata** on the
container, not part of the name; their meanings are in `iso-19650`. Field codes and the
differences between the editions: read
[references/uk-na-fields.md](references/uk-na-fields.md) before you set up a project or
answer "which code means what".

## Pick the edition first

The NA was revised in 2021: fields renamed, recommended field lengths removed, Form and
Discipline code lists revised. Ask which edition the project information standard names.

| Project uses | Run with | Config |
|---|---|---|
| Pre-2021 NA, or a company standard derived from it (default) | no flag | [assets/naming-config.json](assets/naming-config.json): 2-character volume/level, NA type and role lists |
| 2021 NA | `--edition 2021` | [assets/naming-config-2021.json](assets/naming-config-2021.json): any length of A-Z/0-9 per field; warns on Form/Discipline codes outside the annex lists |
| Its own standard | `--config my-project.json` | a copy of either file with the project's patterns and code lists |

With `--edition 2021` the script checks structure and characters. A Form or Discipline code
outside the bundled `reference_codes` (for example the old form `M3`) only gives a warning,
because the lists come from a published reproduction, not the annex text. To enforce a
list, put the project's codes in `codes` in a copy of the config.

## Validate names

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py validate PRJ1-ABC-ZZ-01-DR-A-0001
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py --edition 2021 validate PRJ1-ABC-ZZ-Z1L02-M-A-0001
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py validate --file register.txt --format csv > naming-report.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py --config my-project.json validate --file register.txt
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py validate --file register.txt --format issues > naming-issues.json
```

`--format issues` writes bim-skills issues@1 JSON (category `naming`, stable `data.key`),
which `bcf-workflow` and triage tools read. Exit code 1 if any name is invalid, 2 on input
or config errors.

* Known file extensions (`.pdf`, `.ifc`, `.rvt` ..., list `extensions` in the config) are
  ignored. An unknown one is reported as `unknown extension '.dwfx'` (add it to the list);
  a revision suffix (`.P01`) is reported as a revision in the name.
* A name in lower case gets one hint ("use upper case") instead of an error per field.
* Duplicates: in a `--file` list the same file name twice is flagged; `.pdf` and `.dwg`
  of one container are renditions and pass.

To check every file in a folder, list it first:

```bash
ls exports/ > register.txt
# PowerShell: Get-ChildItem exports -Name | Out-File -Encoding utf8 register.txt
```

Name lists and registers may be UTF-8 (with or without BOM), UTF-16 with a BOM or cp1252;
registers may use `,`, `;` or tab as delimiter.

## Check a document register (status, revision, duplicates)

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py validate --register register.csv \
    --name-col container_name --status-col status --revision-col revision --format csv
```

Each row's name, status code and revision code are checked, and the pair must fit
(`status_rules` in the config; UK NA defaults): S0 with WIP versions (`P01.01`),
S1-S4/S6/S7 with preliminary revisions (`P01`), A1..An and CR with contractual revisions
(`C01`), B1..Bn with preliminary revisions. S5 and unknown codes are rejected. Pass
either or both of `--status-col` and `--revision-col`: a supplied code is validated on
its own, and the pairing is checked only when both columns are present.

A row with data but no name is an error.

A container ID must be unique in a current register, so a repeated name is flagged. If the
CSV is a revision history (one row per revision), add `--allow-history`: then only a repeat
of the same name **and** revision is flagged.

## Generate the next number

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py next --project PRJ1 --originator ABC --volume ZZ \
    --level 01 --type DR --role A --existing register.txt
# -> PRJ1-ABC-ZZ-01-DR-A-0008
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/naming-convention/scripts/iso19650_name.py --edition 2021 next --project PRJ1 --originator ABC \
    --functional ZZ --spatial Z1L02 --form M --discipline A --existing register.txt
```

Either edition's field names work with either config. The script keeps the number width
already used for that prefix and warns when the next number no longer fits it (`9999` ->
`10000`): widen the project's number width before that happens. It ignores case, counts
`...-0007_rev2.pdf` as number 7, and warns about names with that prefix it cannot read
cleanly: check those before you use the result.

## Adapting to a project

Copy the config for the project's edition, then:

* set `pattern` for free fields (project, originator, functional/volume, spatial/level)
  to the agreed lengths;
* replace `codes` lists with the project's agreed lists (an allowed list is stricter
  and catches typos);
* change `delimiter` or add/remove fields for non-UK schemes (the last field is always
  treated as the sequential number by `next`).

## Checking names in other places

* Revit sheets/views and model file names: export lists from Revit and run
  `validate --file`. Names of elements, types, levels and rooms inside a model are
  checked by `naming-convention-check`.
* CDE: most platforms can export a document register to CSV; pass the name column. Some
  CDEs append the revision to exported PDF file names: that is an export setting, not the
  container name, so validate the register column instead of the exported files.

## Limits

* Checks syntax and code lists only. It cannot tell whether a code is semantically right
  (a structural model filed under role `A`), nor whether a number is already reserved in
  another register or in the CDE: run it on the complete register.
* The bundled code lists are the pre-2021 lists as widely published, not copied from the
  annex; the 2021 `reference_codes` come from a government reproduction of the annex
  lists. Neither config is a substitute for the project information standard.
* Status/revision checks follow the UK NA pairing rules; projects with other suitability
  schemes need their own `status_rules`.
* `next` only sees the names you pass in `--existing`; two people generating numbers from
  different snapshots can collide. Reserve numbers in the CDE or register.

## Pitfalls

* Appending status or revision to the name (`...-0001-S2-P01`, `...-0001.P01`): both are
  metadata; keep them in register columns.
* Validating a 2021-annex project with the default config: valid spatial codes such as
  `Z1L02` fail. Use `--edition 2021` or a project config.
* Patterns alone let typos through (`ABD` for `ABC`); load the project's agreed code
  lists into `codes`.
* Mixed number widths (`0008` and `008`) for one prefix; `next` keeps the width already
  used, so fix stray widths in the register first. Spreadsheets drop leading zeros on
  import: format the number column as text.
* Assuming the UK NA at all: many national and company standards change the field order,
  delimiter or code lists, so confirm the project's information standard first.

## Related skills

`midp-tidp` (registers), `iso-19650` (status codes and CDE states), `bep-builder`
(federation strategy and functional breakdown codes).
