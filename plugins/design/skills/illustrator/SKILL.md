---
name: illustrator
description: "Produces architectural presentation graphics in Adobe Illustrator - importing DWG, DXF and PDF plans at a known scale, layer mapping, cleaning linework, layer, colour and lineweight conventions that match the office identity, analysis, programme and circulation diagrams, symbols, graphic styles and swatches, artboards, and exporting for boards (PDF/X, SVG, PNG) or placing into InDesign. Use when the user turns CAD or Make2D drawings into presentation plans, sections or diagrams, sets up an office Illustrator template, or exports vector graphics for a board. Not for render post-production (photoshop), board layout (indesign) or producing the linework in Rhino (rhino-modeling)."
license: MIT
compatibility: "Needs Adobe Illustrator."
---

# Illustrator for architectural graphics

Workflow position: drawings from `rhino-modeling`, `autocad` or `revit-documentation` →
**Illustrator** (graphics) → `indesign` (layout). Renders go through `photoshop`.

## 1. Import at a known scale

| Source | Method | Set |
|---|---|---|
| DWG/DXF | *File > Open* or *Place* | Scale (e.g. 1 unit = 1 mm at 1:100 → "1 mm = 100 mm"), the lineweight scaling option, artboard fit off (option names vary by release; not checked in the 2027 dialog) |
| PDF from Revit/AutoCAD | *File > Open* (choose the page) | Export the PDF from Revit/AutoCAD at a known scale and sheet size (e.g. 1:100 on A1), open it at 100 %, then measure one known dimension |
| Rhino Make2D | Export AI or DWG from Rhino, layers preserved | See `rhino-modeling` for layers and scale |

* Check scale immediately: measure a known dimension with the Measure tool and note it on a
  hidden `_scale-check` layer.
* Lock the source layer as `00_REF` before redrawing over it. Keep the original import file.
* **Before exporting from CAD**, purge and turn off hatch layers you will not use: a DWG
  with dense hatches or nested blocks opens as tens of thousands of paths and makes
  Illustrator crawl. Redraw hatches as pattern swatches instead.

## 2. Clean linework

* Release clipping masks and compound paths that CAD exports create (*Object > Clipping
  Mask > Release*, then select same and delete invisible paths).
* *Select > Same > Stroke weight / Stroke colour* to regroup by meaning, then move to layers.
* Join open wall outlines and close room fills; delete duplicate and zero-length paths.
* Replace CAD fonts with the office font (*Type > Find Font*), or delete the CAD text and
  re-annotate in Illustrator.

## 3. Layers, colour and lineweight

Use one office template (`.ait`) with fixed layers, swatches and graphic styles:

| Layer | Content | Typical stroke (at print scale) |
|---|---|---|
| `10_CUT` | Walls, slabs in section | 0.5-0.7 pt, solid fill |
| `20_PROJ` | Elements in elevation/below | 0.25-0.35 pt |
| `30_BEYOND` | Overhead, hidden | 0.15 pt, dashed or 50% grey |
| `40_FILL` | Room, landscape, programme fills | No stroke |
| `50_ANNO` | Text, dimensions, north arrow, scale bar | Office type styles |
| `60_DIAG` | Arrows, zones, highlights | Graphic styles |

* Define colours as **global swatches** in a named group (office palette); changing one updates
  every object. Use RGB documents for screen, CMYK for offset print (see `photoshop` for colour
  management).
* Store stroke + fill combinations as **graphic styles**; never style objects ad hoc.
* Lineweights are absolute: set them for the final printed scale, and do not scale strokes when
  resizing (*Edit > Preferences > General > Scale Strokes & Effects* off) unless you mean to.
* Thin lines vanish in print: below about 0.1-0.15 pt many inkjet and office printers
  drop or break them (a practitioner range, not a standard). Test-print the thinnest
  style at final size before the set.

## 4. Diagrams

| Diagram | Graphic rules |
|---|---|
| Analysis (sun, wind, views, access) | Base plan at 30-50% grey; one accent colour per theme; arrows as symbols |
| Programme | One fill per use from the palette, legend on the artboard, areas from the model (`area-calculation`), not drawn by eye |
| Circulation | Line style per user group (public, staff, service); weight shows intensity |
| Exploded axonometric | Linework from Make2D; consistent offset and dashed guides |

* Keep a diagram set consistent: same base, scale, palette, arrow and legend style. See
  `diagrams` for general diagram principles.
* Use **symbols** for people, trees, cars, north arrows and scale bars; edit the master once.

## 5. Artboards and export

* One artboard per graphic, sized to the frame it will occupy in InDesign (mm), named
  `P01_plan-L00`.
* Hand off to InDesign by **placing the `.ai` file** (linked); do not paste or embed. Choose the
  artboard on place.
* Exports:

| Use | Format | Settings |
|---|---|---|
| Print board / PDF set | PDF/X-4 | Office preset, fonts embedded, bleed from InDesign |
| Web, interactive | SVG | Presentation attributes, outline or web fonts, minify |
| Slides, social | PNG | *Export for Screens*, 2x, transparent background if needed |

## Limits

* No live link to CAD, Revit or Rhino: a design change means re-importing and redoing
  the graphics on top. Keep the source on `00_REF` so it can be swapped, and agree a
  drawing freeze date before the graphics work starts.
* No drawing scale: the Measure tool and rulers measure artboard size, not real size, and
  a scale bar is a static symbol that must be rescaled by hand when the drawing is.
* Not a CAD tool: no snapping to intersections the way CAD does, no dimensions that update.
* Large imports (hundreds of thousands of paths) make files slow and unstable: clean the
  source in CAD first.

## Checklist

* [ ] Scale verified against a known dimension and noted
* [ ] All linework on template layers; no CAD clipping masks or stray paths left
* [ ] Colours are global swatches, styles are graphic styles
* [ ] Lineweights read correctly at the final print size (test print)
* [ ] Artboards named and sized to their InDesign frames; placed as links

## Pitfalls

* A DWG imported with the wrong unit mapping (1 unit = 1 m instead of 1 mm) is off by a
  factor of 1000 without warning: measure a known dimension straight after import (§1).
* CAD exports hide stray and invisible paths inside clipping masks and compound paths:
  release them before selecting by stroke weight (§2).
* With *Scale Strokes & Effects* on, resizing a drawing to fit a frame changes its
  lineweights: keep it off and set strokes for the print scale (§3).
* Colours that are not global swatches do not follow a palette change: convert them.
* A pasted or embedded drawing in InDesign no longer updates: place the `.ai` linked (§5).
