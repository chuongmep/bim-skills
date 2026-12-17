---
name: spreadsheet-builder
description: "Designs, builds and checks Excel workbooks (.xlsx) that others can trust and maintain - organisation template first, separate input, calculation and output areas, formulas instead of typed numbers, named ranges and data validation, consistent number formats and units, and a check for error values, broken or external references, overwritten formulas, inconsistent formulas and constants hidden in formulas. Use when the user asks for a spreadsheet, calculation sheet, tracker, register, budget or Excel template, or wants an existing workbook reviewed. Not for analysing large datasets (use a database or BI tool)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Spreadsheet builder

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
  unlocked.

## Step 2: build

Create or edit the file with Anthropic's **xlsx** skill
(`/plugin install document-skills@anthropic-agent-skills` after
`/plugin marketplace add anthropics/skills`), which writes formulas and recalculates.
Without it, use openpyxl: write formulas as strings (`"=SUM(C2:C20)"`).

## Step 3: check

```bash
uv run scripts/xlsx_check.py workbook.xlsx            # exit 1 = findings
uv run scripts/xlsx_check.py workbook.xlsx --sheet Calc --format json
```

The script reports:

* error values (`#REF!`, `#DIV/0!`, ...);
* formulas with `#REF!`;
* links to other workbooks;
* typed numbers inside a formula column (overwritten formulas);
* formulas that break their column's pattern;
* constants other than 0 and 1 used in arithmetic inside a formula (`=A2*1.1`), once per
  copied formula with its cell range.

Array formulas are checked too. An unknown `--sheet` name stops with exit 2 and lists the
sheets.

Then test by hand:

1. Change each input to a known value and confirm the outputs by hand calculation.
2. Try edge cases: zero, empty, very large values, wrong types (data validation should
   block them).
3. Confirm the print areas, the frozen header rows and the sheet order.

## Hand over

Hand over with:

* the file path;
* the sheet map (what each sheet is for);
* the inputs the user must fill;
* the assumptions;
* the results of the check and the hand tests.

## Pitfalls

* openpyxl stores formulas without results: other readers and the check see no values,
  and no error values, until the file is opened and recalculated in Excel or LibreOffice.
* Loading with `data_only=True` and saving replaces every formula with its last value;
  keep that mode for reading only.
* Formulas written through openpyxl use English function names and commas whatever the
  user's locale; newer functions need the `_xlfn.` prefix (`_xlfn.XLOOKUP`) or show
  `#NAME?`, and older Excel versions lack them.
* Dates typed as text (`01/04/2027`) sort and calculate wrongly; write real dates with a
  number format.
* Merged cells inside a data block break sorting, filtering and Excel Tables; merge only
  in titles.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
