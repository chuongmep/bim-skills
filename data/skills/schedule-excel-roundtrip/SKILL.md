---
name: schedule-excel-roundtrip
description: "Export Revit schedules and element data to Excel and import edits back safely - approaches (schedule export to TXT, Dynamo, pyRevit, commercial tools, Revit MCP tools), UniqueId or ElementId as the key column, type vs instance parameters, read-only and calculated fields, units and number formats, Yes/No and empty values, data validation lists, locked key columns, change log, dry run with diff before writing, transactions per batch and re-export to verify. Use when the user wants to edit Revit parameters in Excel and bring the values back, or builds such a tool. Not for workbook design in general (spreadsheet-builder) or schedule layout inside Revit (revit-documentation)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Export and import steps need Autodesk Revit (with Dynamo, pyRevit or a Revit MCP server)."
---

# Revit schedule to Excel and back

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

The export is easy; the import is where data gets damaged. Treat the import as a model
change: key, validate, diff, write, verify.

## Approaches

| Route | Export | Import | Notes |
|---|---|---|---|
| Revit built-in | File > Export > Reports > Schedule, with the schedule view open (`.txt`, delimited) | None | Formatted values with units; read-only snapshot. UniqueId is not a schedulable field, so this export can never be imported back by key (true in the versions we know; unverified for Revit 2026/2027). Use one of the routes below for round trips |
| Dynamo (`dynamo`) | `Data.ExportExcel` or an OpenXML package | `Data.ImportExcel` | No Excel install needed with OpenXML nodes (check your version) |
| pyRevit (`pyrevit`) | Script with `openpyxl` (CPython) or CSV | Same | Full control; best for a repeatable team tool |
| C# add-in (`revit-api`) | Any library | Same | For large models and installers |
| Commercial tools | Built in | Built in | Several vendors offer Revit-Excel links; check current tools and licences |
| Revit MCP tools | Export schedule to Excel | Import from Excel | Some users have these; still follow the checks below |

## Workbook layout

* Column A: **UniqueId** (stable across sessions and file saves); ElementId as a helper
  column only, since it can change on worksharing operations and copies.
* One sheet per category, or one for instances and one for types.
* Header row with parameter name plus unit, e.g. `Width [mm]`; mark read-only columns
  with `[RO]` (`Area [m2] [RO]`) so `excel_diff.py` flags edits to them. Keep the
  parameter identity (BuiltInParameter, shared GUID) on a separate sheet without the key
  column (the diff skips it), not in a hidden row under the header, which would be read
  as data. Pass `--header-row` if the header is not row 1.
* Headers must be unique on each sheet, and nobody may rename or delete sheets: the diff
  matches by sheet and header name. It reports breaches as problems and does not compare
  those columns or rows.
* Lock the key and read-only columns (sheet protection), grey them out; data validation
  lists for parameters with fixed values (fire rating, Yes/No, phase).
* Design rules for the workbook itself: `spreadsheet-builder`.

## What can be written

| Field | Rule |
|---|---|
| Type parameter | Edit once per type, on a Types sheet; writing it changes every instance |
| Read-only (Area, Volume, Family, Count) | Export for reference, never import |
| Formula or calculated values | Read-only from the instance; change the formula in the family |
| Yes/No | Export as `Yes`/`No` or `1`/`0`, one convention; import maps to 1/0 |
| Empty cell | Decide: "leave unchanged" (default) or "clear value"; never both silently |
| Element (ElementId) values (Level, Material) | Export the name, import by looking the name up; reject unknown names |

Instance vs type, StorageType and the return value of `Set`:
`references/parameters.md` in the `revit-api` skill.

## Import procedure

1. **Re-read** the model and match rows by UniqueId; report rows with no match (deleted
   elements) and elements missing from the sheet.
2. **Validate** each changed cell: type, unit, allowed values, read-only, duplicates of
   values that must be unique (Mark, room Number).
3. **Dry run:** produce a diff (UniqueId, parameter, old value, new value) and show counts
   per parameter; get confirmation before writing:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/schedule-excel-roundtrip/scripts/excel_diff.py exported.xlsx edited.xlsx --read-only Family --read-only Area
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/schedule-excel-roundtrip/scripts/excel_diff.py exported.xlsx edited.xlsx --read-only Area --format csv > changes.csv
   ```

   It matches rows by `UniqueId` (`--key`) on every shared sheet and also reports edits to
   read-only columns (`--read-only Area` also matches `Area [m2]`; or a header ending in
   `[RO]`), duplicate or empty keys, repeated headers, and rows, columns or key sheets added or removed
   (exit 0 no differences, 1 differences, 2 bad input). Text that came back as a number
   (`'001'` -> `1`, Excel dropped the leading zeros) is a problem, not a change. `--format csv` is the import list:
   it is refused (exit 1, error on stderr) while any problem remains, so only a clean
   diff reaches the import.
4. **Write** in a named transaction per batch (per category or per few thousand
   elements), on a synced, backed-up model; check the `Set` result per value.
5. **Log** every change and every failure with the reason; keep the log with the workbook.
6. **Re-export** and compare with the edited sheet; the diff should be empty.

## Pitfalls

* Excel turns `01`, `1-2` and long numbers into numbers or dates. Format key and code
  columns as Text before anyone types; `excel_diff.py` catches `'001'` -> `1`, but not
  `1-2` turned into a date.
* ElementId as the key: it can change on worksharing operations and copies, so rows
  land on the wrong element. Match on UniqueId.
* Sorting one column alone breaks rows; protect the sheet or use an Excel table.
* Two people editing exported copies: the last import wins. Export with a timestamp and
  refuse imports older than the last write, or merge by diff.
* Elements borrowed by others in a workshared model fail to write; report them, do not
  retry blindly. Import only elements you own or can borrow, and check ownership
  (`WorksharingUtils.GetCheckoutStatus`) before the write, not after.
* `excel_diff.py` reads the values Excel cached at the last save. A workbook written by a
  script and never opened in Excel has no cached values: its formula cells read as empty,
  i.e. as cleared values. Open and save it in Excel first, or keep formulas out of data
  columns.
* Round-tripping `AsValueString()` text loses precision to display rounding; export plain
  numbers in one stated unit (see Units).

## Units

* Export numbers as plain values in one stated unit (no unit text in cells, no rounding
  from display formats); import by converting from that unit to internal feet with
  `UnitUtils`.

## Limits

* `excel_diff.py` only produces the change list; writing to Revit is the add-in, Dynamo,
  pyRevit or MCP tool's job (with its own transaction and log).
* It reads `.xlsx`/`.xlsm` only (not `.xls` or `.csv`), and does not validate data types
  or allowed values: step 2 (Validate) is still yours, against the parameter definitions.
* Type versus instance, StorageType and unit conversion are checked in Revit at write
  time, not in the workbook.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
