---
name: revit-documentation
description: Produces drawing sets from Revit consistently - view templates and view naming, scope boxes and dependent views, sheets and title blocks, tags, keynotes and legends, schedules, revisions and issue sheets, and batch export to PDF and DWG with consistent settings. Use when the user sets up views and sheets, standardises drawing output, issues a revision, or exports a drawing set from Revit. Not for modelling (revit-modeling) or CAD layer standards (autocad).
---

# Revit documentation

## Views

* **Control every view with a view template.** Use one template for each drawing type and
  scale (for example `ARC_Plan_1-100`, `ARC_Section_1-50`). Templates fix the visibility,
  graphics, phase, detail level, underlay and filters. Leave a property unchecked
  ("not controlled") only when it must vary from view to view.
* **Names:** follow the project standard (level, zone, type, scale), with the title on
  the sheet coming from the *Title on Sheet* parameter.
* **Large floors:** use scope boxes for the crop regions, and dependent views for each
  zone with matchlines.
* **Working views** go in their own browser folder and are never placed on sheets.
  Delete them before issue.

## Sheets

* Use the title block family from the template. Sheet number and name follow the
  naming standard, and the title block reads the project information and sheet
  parameters. Never type in the title block by hand.
* Use guide grids, so views sit in the same place on every sheet.
* Make legends and key plans once, then place them on many sheets.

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

1. Create the revision (sequence, date, description, issued to). Set the
   numbering per sheet or per project, as the standard requires.
2. Draw revision clouds on the changed views, and assign them to the revision.
3. Check that the sheet's revision schedule shows the new revision. Mark the
   revision *Issued* after issue, which locks the clouds.
4. Keep an issue register (a drawing list schedule with the revision and status
   columns).

## Export

* **PDF:** use the built-in PDF export (Revit 2022+) with a saved setup: naming rule from
  sheet number, revision and name; vector output; colour or black lines as the standard
  requires. Use one PDF per sheet unless a combined set is asked for.
* **DWG:** use an export setup with the layer mapping table of the CAD standard. Keep
  the shared coordinates when the receiver needs them, and bind the views onto the
  sheets if they need one file per sheet (`cad-interop`).
* Use print or view sets to save sheet selections.
* Check the exported files, not only the Revit views: missing fonts, line weights, and
  images that did not export.

## Units

* Schedule fields format units and rounding per field; totals add unrounded values, so a
  column of rounded areas may not add up to the total shown.
* State the unit in every schedule header and on sheets (m², mm, m).
* General unit checks: `cad-interop`.
