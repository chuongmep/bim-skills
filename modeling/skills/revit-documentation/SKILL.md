---
name: revit-documentation
description: "Produces consistent drawing sets in Revit: views, sheets, annotation, schedules, revisions and PDF export, with a script that checks exported PDF/DWG files against the drawing register. Use when the user sets up view templates and view names, scope boxes and dependent views, sheets and Sheet Collections, key plans, keynotes or legends, issues a revision, fixes schedule totals, or batch-exports and publishes sheets. Not for modelling (revit-modeling), template content (template-setup), DWG export and layer mapping (cad-interop) or schedule-Excel round trips (schedule-excel-roundtrip)."
license: MIT
compatibility: "Needs Autodesk Revit. The issue check script needs uv and Python 3.10+ (standard library only)."
---

# Revit documentation

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Views

* **Control every view with a view template** (the templates themselves are kept in the
  project template: `template-setup`). Use one template for each drawing type and
  scale (for example `ARC_Plan_1-100`, `ARC_Section_1-50`). Templates fix the visibility,
  graphics, phase, detail level, underlay and filters. Leave a property unchecked
  ("not controlled") only when it must vary from view to view.
* **Names:** follow the project standard (level, zone, type, scale), with the title on
  the sheet coming from the *Title on Sheet* parameter.
* **Large floors:** use scope boxes for the crop regions, and dependent views for each
  zone with matchlines. Dependent views share the parent's view template, properties and
  annotation, but each has its own crop or scope box: moving the parent's scope box does
  not move dependents that have their own.
* **Working views** go in their own browser folder and are never placed on sheets.
  Delete them before issue.

## Sheets

* Use the title block family from the template. Sheet number and name follow the
  naming standard, and the title block reads the project information and sheet
  parameters. Never type in the title block by hand.
* Use guide grids, so views sit in the same place on every sheet.
* **Sheet Collections (Revit 2025+):** group sheets per package or discipline. A sheet
  sits in one collection or directly in the model, and its number must be unique only
  there, so the same number can appear once per collection (last verified: 2026-12-17,
  Revit 2025 help). Before relying on that, check that the CDE, the PDF naming rule and
  any add-ins do not assume unique numbers. The export and print dialogs filter by
  collection. Set up the collections in the template (`template-setup`).

## Annotation

* Tag with tag families that read parameters: door marks, room names, fire ratings.
  Do not type text notes for data that the model holds.
* Keynotes come from one keynote file per project, and the keynote legend goes on the
  sheet.
* Use dimension and text types from the template only. Do not override line weights
  by hand.

## Schedules

* Filter, sort and group in the schedule. Calculated values are formulas, never typed
  numbers.
* Use key schedules for standard values such as room finishes.
* Export to Excel for review. Values should come back through the model, not through
  edits to the exported file.

## Revisions and issue

1. Create the revision (sequence, date, description, issued to) in *Sheet
   Issues/Revisions*. Set revision numbering per sheet or per project, and pick or create
   the *numbering sequence* (Revit 2022+: several numeric or alphanumeric sequences with
   prefix and suffix), as the standard requires.
2. Draw revision clouds on the changed views, and assign them to the revision. A cloud
   in a view counts for the sheet that holds the view; a cloud drawn on the sheet itself
   counts for that sheet only and stays there if the view moves. Clouds outside a view's
   crop are reported to still count (unverified per version): check the revision schedule.
3. Check that the sheet's revision schedule shows the new revision. Mark the
   revision *Issued* after issue, which locks the clouds.
4. Keep an issue register (a drawing list schedule with the revision and status
   columns).

## Export

* **PDF:** use the built-in PDF export (Revit 2022+) with a saved setup: naming rule from
  sheet number, revision and name; vector output; colour or black lines as the standard
  requires. Use one PDF per sheet unless a combined set is asked for.
* **DWG:** export setup, layer mapping and coordinates: `cad-interop` (the one home for
  DWG export).
* Use print or view sets to save sheet selections.
* **Cloud publish:** for a cloud workshared model, publish the sheet set to Forma Data Management
  (formerly Autodesk Docs)
  so the CDE holds the issued sheets; folder states and permissions: `cde-administration`.
* Check the exported files, not only the Revit views: missing fonts, line weights, and
  images that did not export.

**Before issue, check the set.** Export the sheet list schedule (*Sheet Number*,
*Sheet Name*, *Current Revision*) to CSV as the register, with group headers, footers and
blank lines off (a schedule title above the header row is skipped), then run:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/revit-documentation/scripts/issue_set_check.py issue/ --register register.csv --ext pdf,dwg
```

It matches each file to the register by sheet number with `--pattern` (default
`{number}_{rev}_{name}`) and reports `missing`, `extra`, `duplicate`, `rev-mismatch` and
`name-mismatch` (names compared without case, spaces and punctuation). A register without
the revision or name column is a finding (`not-checked`); pass `--rev-col ""` to leave it
out on purpose. A number on two rows is `duplicate-number`: with Sheet Collections add the
collection field to the schedule and pass `--collection-col "Sheet Collection"` (use your
column's header), and put `{collection}` in `--pattern` when file names carry it.
`--format issues` writes issues@1. Then check by eye what it cannot see:

* [ ] The revision on each title block equals the revision in the issue register (the
      script reads file names, not PDF content).
* [ ] The title block content and the drawing record meet the client's and the
      jurisdiction's rules.

## Units

* Schedule fields format units and rounding per field; totals add unrounded values, so a
  column of rounded areas may not add up to the total shown.
* State the unit in every schedule header and on sheets (m², mm, m).

## Pitfalls

* **One sheet per view:** any view except legends and schedules can sit on one sheet only;
  for a key plan on every sheet use a key plan annotation family with a zone parameter, a
  legend, or a duplicate view per sheet.
* **Typed data:** text typed into title blocks or notes goes stale; read it from parameters.
* **Uncontrolled template properties:** every property left unchecked in a view template
  lets views drift; uncheck only what must vary.
* **Issued too early:** marking a revision *Issued* locks its clouds; assign every cloud first.
* **Edits in exported schedules** never return to the model; change values in Revit.

## Limits

* The built-in PDF export (2022+) has no PDF/A and no layer (OCG) option in its documented
  settings or API (last verified: 2026-12-17); use a PDF printer or post-processing when the
  client requires them.
* A view (other than legends and schedules) can sit on one sheet only.
* Print and view sets save sheet selections, not per-sheet print settings.
* Rounded schedule values do not add up to the unrounded total (see Units).
* `issue_set_check.py` checks names and counts only; it does not open PDFs or DWGs. A sheet
  number that contains the pattern separator (`_`) needs another `--pattern`.
