---
name: spreadsheet-builder
description: "Designs, builds and checks Excel workbooks (.xlsx) that others can trust and maintain - organisation template first, separate input, calculation and output areas, formulas instead of typed numbers, named ranges and data validation, consistent number formats and units, and a check for error values, broken or external references, overwritten formulas, inconsistent formulas and constants hidden in formulas. Use when the user asks for a spreadsheet, calculation sheet, tracker, register, budget or Excel template, or wants an existing workbook reviewed. Not for analysing large datasets (a database or BI tool; see bim-data-analysis, powerbi-bim), schedule round-trips with a model (schedule-excel-roundtrip) or translating a workbook (translation-glossary)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Spreadsheet builder

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Step 0: ask first (one message)

1. Is there a template or an earlier workbook to follow (sheet layout, styles, logo)?
2. Who uses the workbook, and what do they enter, read or decide with it?
3. What are the inputs, the rules or formulas, and the outputs?
4. Units, currency, locale (decimal separator, date format), and the Excel version.

## Step 1: design the structure

| Sheet | Contents | Rules |
|---|---|---|
| `README` | Purpose, how to use, version, author, change log | Always include it for shared workbooks |
| `Inputs` | Every value a user may change | Light-yellow input cells, data validation, units in the labels |
| `Calc` | Calculations | Formulas only, no typed numbers, no manual edits |
| `Outputs` / reports | Results, charts, print areas | Values come from `Calc` by reference |
| `Lists` | Drop-down sources and lookup tables | Excel Tables (`ListObject`), hidden only if users never need them |

* Each row means one thing and each column means one thing. Build lists as Excel Tables
  so formulas use structured references and grow with the data.
* Name the key inputs (`VAT_Rate`, `Project_Start`) and use the names in formulas.
* Put every assumption in a labelled cell, never inside a formula (`=A2*1.1`).
* Keep one formula pattern per column. Totals go in a separate row, outside the block.
* Use the same number format for the same quantity everywhere. Put the units in the
  headers.
* Protect the formula cells and sheets only after testing, and leave the input cells
  unlocked. Sheet protection prevents accidents, not access: its password is weak and
  easy to remove. Never use it to keep data confidential.

### Formula rules

* Lookups use exact match: `XLOOKUP`, or `INDEX`/`MATCH` with match type `0`. `VLOOKUP`
  without its fourth argument does an approximate match and returns a wrong row silently
  when the list is not sorted.
* Catch a missing lookup with `IFNA`, not `IFERROR`: `IFERROR` also hides `#REF!`,
  `#DIV/0!` and typing errors.
* Excel keeps 15 significant digits. Round money with `ROUND` where it is stored or
  compared, and compare decimals with a tolerance (`ABS(a-b)<0.005`), not `=`.
* Avoid volatile functions (`INDIRECT`, `OFFSET`, `TODAY`, `NOW`, `RAND`) in large
  models: they recalculate on every change and hide what depends on what.
* Excel limits: 1,048,576 rows by 16,384 columns, 8,192 characters per formula, 64
  nested function levels, 255 arguments per function, 15-digit precision; sheet names
  at most 31 characters, without `/ \ ? * : [ ]`. Last verified: 2026-12-17 (Microsoft
  "Excel specifications and limits" and "Rename a worksheet").

## Step 2: build

Create or edit the file with Anthropic's **xlsx** skill
(`/plugin install document-skills@anthropic-agent-skills` after
`/plugin marketplace add anthropics/skills`), which writes formulas and recalculates.
Without it, use openpyxl: write formulas as strings (`"=SUM(C2:C20)"`).

**Recalculate before checking.** Error values exist only after a calculation. A file
written by openpyxl has formulas and no results until the xlsx skill's recalculation runs
or the file is opened, recalculated (Excel: Ctrl+Alt+F9) and saved in Excel or
LibreOffice. A plain headless LibreOffice conversion may keep stale values, depending on
its "recalculation on file load" setting. XlsxWriter stores 0 as the result of every
formula and asks Excel to recalculate on opening: open, recalculate and save such a file
before you run `xlsx_check.py`.

## Step 3: check

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/spreadsheet-builder/scripts/xlsx_check.py workbook.xlsx            # exit 1 = findings
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/spreadsheet-builder/scripts/xlsx_check.py workbook.xlsx --sheet Calc --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/spreadsheet-builder/scripts/xlsx_check.py workbook.xlsx --allow-constants 12,100,1000
```

The script reports:

* error values, classic (`#REF!`, `#DIV/0!`, ...) and newer (`#SPILL!`, `#CALC!`,
  `#FIELD!`, `#BLOCKED!`, `#CONNECT!`, `#BUSY!`, `#UNKNOWN!`, `#PYTHON!`);
* formulas and defined names with `#REF!`;
* links to other workbooks (in formulas, or stored external-link parts);
* very hidden sheets (hidden sheets are noted on stderr);
* typed numbers inside a block of formulas, down a column or across a row (overwrites),
  and typed dates or text with a formula of the block on both sides;
* formulas that break their column's or row's pattern;
* constants other than 0 and 1 used in arithmetic inside a formula (`=A2*1.1`), once per
  copied formula with its cell range; accept conversion factors with `--allow-constants`.

**`not-calculated`** means no formula has a cached value, or every one is the 0 a library
wrote: the error checks could not run.
Recalculate and run again. Use `--structure-only` only when recalculating is impossible,
and say in the handover that error values were not checked.

Then test by hand:

1. Change each input to a known value and confirm the outputs by hand calculation.
2. Try edge cases: zero, empty, very large values, wrong types (data validation should
   block them).
3. Confirm the print areas, the frozen header rows and the sheet order.

## Hand over

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/spreadsheet-builder/scripts/xlsx_map.py workbook.xlsx              # Markdown sheet map for README and handover
```

`https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/spreadsheet-builder/scripts/xlsx_map.py` lists each sheet (visible, hidden, very hidden) with its used range,
Excel Tables, data validation, protection, print area and frozen panes, plus the defined
names. Paste it into the `README` sheet and the handover note, then add what each sheet is
for. Hand over with:

* the file path;
* the sheet map (what each sheet is for);
* the inputs the user must fill;
* the assumptions;
* the results of the check and the hand tests.

Before a workbook leaves the company, run Excel's Document Inspector (File > Info > Check for
Issues) on a copy. It can remove comments, author metadata, hidden sheets, rows and columns;
formulas that use them then break. It only reports links to other workbooks, embedded files
and the cached data of pivot tables: remove those by hand, or send values or a PDF. Last
verified: 2026-12-19 (Microsoft, "Remove hidden data and personal information by inspecting
workbooks").

## Pitfalls

* Loading with `data_only=True` and saving replaces every formula with its last value;
  keep that mode for reading only.
* Formulas written through openpyxl use English function names and commas whatever the
  user's locale. Newer functions need a prefix in the file: `_xlfn.` for `XLOOKUP` and
  `UNIQUE`, `_xlfn._xlws.` for `FILTER` and `SORT`. Without the right prefix Excel shows
  `#NAME?`; older versions lack these functions. Last verified: 2026-12-19 (XlsxWriter docs,
  "Working with Formulas").
* Dates typed as text (`01/04/2027`) sort and calculate wrongly; write real dates with a
  number format.
* Merged cells inside a data block break sorting, filtering and Excel Tables; merge only
  in titles.
* Dynamic-array formulas (`FILTER`, `UNIQUE`, `SORT`) written by a library may open with
  an implicit-intersection `@` and return one value instead of spilling. Unverified for
  every library and Excel build: open the file in Excel and check that they spill.

## Limits

* `xlsx_check.py` has no calculation engine. It cannot find circular references, check
  that a result is right, or see an error in a formula that was never calculated.
* Pattern checks need at least 3 formulas in a column or row. A wrong formula in a short
  block, or a block where most formulas are wrong, is not found. Typed text at the edge of
  a block, or alternating with its formulas, is taken for a label or unit.
* It reads `.xlsx` and `.xlsm` only (not `.xls`, `.xlsb`, `.ods`), and does not check
  conditional formats, data validation rules, pivot tables, charts, Power Query or macros.
* It loads the workbook twice in full; very large files need much memory.
* Hand tests are the only proof that the outputs are right.

## Resources

When the workbook is write-only and heavily formatted (reports, charts) and nobody needs
to read it back in Python, read [references/resources.md](references/resources.md).
