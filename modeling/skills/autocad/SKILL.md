---
name: autocad
description: "Sets up, cleans and checks AutoCAD DWG/DXF drawings to a CAD standard, with a DXF audit script. Use when the user builds a DWT template (layers, CTB/STB plot styles, annotative styles), cleans a received drawing (PURGE, AUDIT, OVERKILL), fixes broken xref paths, block scale or ByLayer/ByBlock problems, batch-processes drawings with .scr, accoreconsole or AutoLISP, or audits a DXF. Not for Revit-to-DWG export (cad-interop), Civil 3D objects (civil3d) or .NET code (autocad-api)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Drawing steps need AutoCAD; the script reads DXF files without it."
---

# AutoCAD

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Standard first

Agree on the standard before drawing or checking:

* the template (`.dwt`);
* the layer list;
* the plot style;
* the text and dimension styles;
* the block library;
* the naming of files and layouts.

| Topic | Rule |
|---|---|
| Layers | Use a naming scheme, for example AIA `A-WALL-FULL` or ISO 13567 fields, and keep it in the template. Draw objects on their layer. Use layer `0` only inside block definitions |
| Properties | Colour, linetype and lineweight are set **ByLayer**. Overriding object properties breaks the plotting standard |
| Plot styles | Use CTB (by colour) or STB (by named style), as the standard says, and keep one per project |
| Units | Set `INSUNITS` and drawing units (mm or m) in the template, and keep them the same as the xrefs |
| Annotation | Use annotative text, dimensions and hatches, and draw at 1:1 in model space. Use one text style per purpose |
| Blocks | Build blocks on layer `0` with ByBlock properties when they must take the insertion layer. Store data in attributes and extract it with DATAEXTRACTION |
| Xrefs | Use Attach for references that should nest, Overlay for backgrounds. Use **relative paths**. Do not bind xrefs except for issue or archive |
| Layouts | Use one layout per sheet, the title block as an xref or block with attributes, viewports locked at the standard scales, and the Sheet Set Manager for numbering |

## Clean a drawing received from others

1. `RECOVER` if the drawing will not open cleanly, then `AUDIT` (fix errors: Yes).
2. `-PURGE`: purge all, nested, including registered applications (`-PURGE` → `R`)
   and zero-length geometry or empty text.
3. `OVERKILL` to remove duplicate and overlapping objects. It changes geometry (merges
   collinear lines, deletes overlaps), so run it on a copy and compare entity counts.
   **Bloat:** a small drawing that is slow or many MB usually carries thousands of
   registered applications (`-PURGE` → `R`), DGN linetype data (*PURGE > Purge orphaned
   data* in recent versions; unverified per release) or hundreds of annotation scales
   (`-SCALELISTEDIT` → `R` to reset, after removing unused scales from objects).
4. Check the units and move the geometry to the agreed origin or coordinates (see
   `shared-coordinates`). Never scale the geometry to fix units without checking.
5. Map the layers to your standard (`LAYTRANS`), and set the object properties back to
   ByLayer (`SETBYLAYER`).
6. Explode or remove proxy objects from vertical products, if the receiver does not
   have them. Ask first.

## Check

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/autocad/scripts/dxf_audit.py plan.dxf --layer-pattern "^[A-Z]-[A-Z]{4}(-[A-Z0-9]{4})*$"
```

The script reads **DXF** files. Convert DWG to DXF first with the free ODA File
Converter, or with `DXFOUT` in AutoCAD. It reports the version, units, extents, layers,
blocks, xrefs and layouts, and it flags:

* units that are not set;
* objects on layer `0`, and model-space objects not ByLayer (`bylayer-overrides`);
* layer names that break the pattern;
* unused layers and blocks;
* missing xrefs;
* proxy objects;
* geometry more than 10 km from the origin (for a unitless drawing: raw coordinates above
  10 000 000, which is 10 km even in mm);
* more than 100 registered applications or 50 annotation scales (`--max-regapps`,
  `--max-scales`);
* zero-length lines;
* audit errors.

Extents come in drawing units and in metres (`extents_m`). Exit code 1 means there are
findings; `--format issues` writes issues@1 for `qaqc-report`.

## Automate

* **Script files** (`.scr`): command sequences for batch work across many drawings.
  Run them headless with `accoreconsole.exe /i drawing.dwg /s job.scr`. The console loads
  no user interface, menus or modules that need the editor: LISP with `(command ...)`
  works, dialogs do not, and ActiveX (`vla-`) calls may fail (unverified per release).
* **AutoLISP:** for custom commands. Since AutoCAD LT 2024, AutoLISP runs in LT too.
* For data extraction and checks without AutoCAD, use **ezdxf** in Python on DXF files.
  For the .NET API, see the programming plugin.

Always work on copies when you batch-edit, and keep a log of the files changed.

## Units

* Insertion scale between drawings and blocks follows `INSUNITS` of each file; a block
  drawn in m inserted in a mm drawing scales by 1000. Set it before inserting.
* General unit checks: `cad-interop`.

## Pitfalls

* **Rescaling to fix units:** scaling geometry without setting `INSUNITS` makes blocks and
  xrefs insert at the wrong scale again; set `INSUNITS`, then scale once against a known dimension.
* **Plots wrong but looks right on screen:** object overrides instead of ByLayer under
  the CTB/STB; run `SETBYLAYER`.
* **Absolute xref paths** break as soon as the folder is moved or sent; use relative paths
  and eTransmit for issue.
* **Dialogs in headless runs:** `accoreconsole` shows no dialogs, so `.scr` files must use
  the command-line forms (`-PURGE`, `-LAYER`, `-INSERT`) and set `FILEDIA 0`.

## Limits

* `dxf_audit.py` reads DXF only (convert DWG with the ODA File Converter, a separate
  install). It does not check plot styles, annotation scale use per object, text styles,
  dimension styles or what sits in paper space.
* `bylayer-overrides` counts model-space objects only, not objects inside blocks.
* Proxy objects can be counted but not read; their data needs the vertical product.
* `AUDIT` and `RECOVER` repair the structure, not wrong content (units, layers, overlaps).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
