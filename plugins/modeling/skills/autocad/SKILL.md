---
name: autocad
description: "Produces and cleans AutoCAD drawings to a CAD standard - layer naming (AIA, ISO 13567 or company), colour, lineweight and plot styles (CTB/STB), blocks and attributes, xrefs with relative paths, model and paper space with annotative scaling, sheet sets, drawing clean-up (AUDIT, PURGE, OVERKILL, RECOVER), batch work with scripts and AutoLISP, and an audit script for DXF files. Use when the user drafts or checks DWG/DXF drawings, sets up a CAD standard or template, cleans drawings received from others, or automates repetitive AutoCAD tasks. Not for exporting Revit to DWG (cad-interop) or civil design objects (civil3d)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Drawing steps need AutoCAD; the script reads DXF files without it."
---

# AutoCAD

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
3. `OVERKILL` to remove duplicate and overlapping objects.
4. Check the units and move the geometry to the agreed origin or coordinates (see
   `shared-coordinates`). Never scale the geometry to fix units without checking.
5. Map the layers to your standard (`LAYTRANS`), and set the object properties back to
   ByLayer (`SETBYLAYER`).
6. Explode or remove proxy objects from vertical products, if the receiver does not
   have them. Ask first.

## Check

```bash
uv run scripts/dxf_audit.py plan.dxf --layer-pattern "^[A-Z]-[A-Z]{4}(-[A-Z0-9]{4})*$"
```

The script reads **DXF** files. Convert DWG to DXF first with the free ODA File
Converter, or with `DXFOUT` in AutoCAD. It reports the version, units, extents, layers,
blocks, xrefs and layouts, and it flags:

* units that are not set;
* objects on layer `0`;
* layer names that break the pattern;
* unused layers and blocks;
* missing xrefs;
* proxy objects;
* geometry more than 10 km from the origin;
* audit errors.

Exit code 1 means there are findings.

## Automate

* **Script files** (`.scr`): command sequences for batch work across many drawings.
  Run them headless with `accoreconsole.exe /i drawing.dwg /s job.scr`.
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
* **Overrides instead of ByLayer:** a drawing with object colour or lineweight overrides
  looks right on screen and plots wrong under the CTB/STB; run `SETBYLAYER`.
* **Absolute xref paths** break as soon as the folder is moved or sent; use relative paths
  and eTransmit for issue.
* **Dialogs in headless runs:** `accoreconsole` shows no dialogs, so `.scr` files must use
  the command-line forms (`-PURGE`, `-LAYER`, `-INSERT`) and set `FILEDIA 0`.
* **DWG into the audit script:** `dxf_audit.py` reads DXF only; convert first.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
