---
name: indesign
description: "Lays out presentation boards, portfolios, design reports and competition panels in Adobe InDesign - document setup with bleed and slug, parent (master) pages, column and baseline grids, paragraph, character and object styles, linked images rather than embedded, live preflight, package and font licences, output intent, and PDF export presets (PDF/X-4, PDF/X-1a, screen PDF), plus pdf_preflight.py to check page size, file size, embedded fonts and anonymity of the exported PDF. Use when the user builds a board or portfolio template, places renders and drawings for print, checks a layout before sending to print or a competition upload, or exports a print-ready PDF. Not for editing images (photoshop), drawing graphics (illustrator) or slide decks (presentation-deck)."
license: MIT
compatibility: "Needs Adobe InDesign; pdf_preflight.py needs uv and Python 3.10+."
---

# InDesign for boards and portfolios

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Workflow position: `photoshop` images and `illustrator` graphics → **InDesign** (layout and
final PDF). InDesign owns typography and layout only; fix images and graphics at the source.

## 1. Document setup

| Item | Board / panel | Portfolio / report |
|---|---|---|
| Size | As the brief (A1/A0, or competition px/mm) | A4/A3, facing pages on |
| Bleed | 3-5 mm (printer's value) | 3 mm |
| Slug | 10-15 mm for job name, date, panel no. (non-printing in final) | Optional |
| Margins | Brief's safe zone; competition anonymity zones | Inside margin larger for binding |

* Read the competition brief first: size, orientation, file size limit, required text, and
  anonymity (no names or logos on anonymous entries).
* Background images and fills run to the bleed line; text stays inside the margins.
* Very large panels and banners can exceed InDesign's maximum page size (5486.4 mm,
  216 in, per side as documented by Adobe; not re-checked 2026-12-17): lay them out at
  half or quarter scale and tell the printer the output scale.

## 2. Grid

* **Column grid:** e.g. 12 columns on A1 landscape, gutter equal to the baseline increment
  multiple. Images snap to column edges.
* **Baseline grid:** set the increment to body leading (e.g. 12 pt); align body text to it so
  columns line up across the board and the set.
* Define both on the **parent page**, not per page.

## 3. Parent pages

* `A-Board`: grid, panel number, project title, north/scale placeholders, slug info.
* `B-Full-bleed`: same text items, no margins for image-led pages.
* Put repeated items only on parents; use text variables for title, date and page number.

## 4. Styles (no local formatting)

| Style type | Examples |
|---|---|
| Paragraph | `Title`, `H1`, `Body`, `Caption`, `Label-drawing` (with baseline alignment) |
| Character | `Bold`, `Area-figure`, `Superscript-m2` |
| Object | `Image-frame` (fit, no stroke), `Caption-frame`, `Drawing-frame` (fit content proportionally) |
| Swatches | Office palette, imported from the `illustrator` template (same names) |

* A `+` after a style name means local overrides: clear them before release.
* Load styles from the office template (*Load All Text Styles*) so every project matches.
* Repeated text from a table (panel numbers and titles, sheet registers, room data
  sheets): use *Window > Utilities > Data Merge* with a CSV or TXT source instead of
  typing it per page; for whole board sets built again and again, script InDesign
  (ExtendScript or UXP) or generate IDML.

## 5. Links

* **Place, never paste**: images and `.ai` files stay linked (*Links* panel); embedding bloats
  the file and breaks updates.
* Keep links in a project `Links/` folder with relative structure; relink after moving.
* Check *Effective ppi* in the Links panel: at least 150 for boards, 300 for offset print.
  Fix low resolution at the render, not by scaling up.

## 6. Preflight, package, export

* Turn on **live preflight** with an office profile: missing/modified links, overset text,
  low resolution, RGB in CMYK jobs if required, missing fonts.
* *File > Package* for handover or printer: copies fonts, links and the IDML.
  **Font licences** may forbid sending font files to third parties, and Adobe Fonts
  (activated through Creative Cloud) are not copied by Package at all: check the licence,
  or send a PDF/X instead of the package.
* PDF presets:

| Use | Preset | Notes |
|---|---|---|
| Print shop, modern RIP | PDF/X-4 | Keeps transparency and RGB with profiles. Set *Output > Output Intent* to the printer's profile (for example a FOGRA or GRACoL characterisation they name), not the default document CMYK |
| Older RIP or printer demands it | PDF/X-1a | Flattens transparency, converts to CMYK |
| Competition upload, email | *High Quality Print* as a base, saved as a custom preset | Compression: bicubic downsample colour/greyscale images to 150-200 ppi (above 225 ppi), JPEG quality High; check the file size against the upload limit and zoom 200 % on one render |

* Include bleed and crop marks only when the printer asks; competition uploads usually want
  trim size without marks.
* Open the PDF in Acrobat, check *Output Preview* and one page at 100% before sending.
* Check the exported PDF against the brief:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/indesign/scripts/pdf_preflight.py board.pdf --size 841x594 --max-mb 20
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/indesign/scripts/pdf_preflight.py entry.pdf --size 594x841 --max-mb 20 --anonymous --forbid "Office Name" --format json
  ```

  It checks trim size (either orientation), file size, fonts without an embedded
  program, and, with `--anonymous` and `--forbid`, names in the document metadata, the
  whole XMP packet (title, copyright, credit...), the extractable text, links and comments,
  and the file name. Spaces, line breaks and punctuation are ignored, so
  `StudioName_entry.pdf` and `studioname.com` match `Studio Name`. Pages without
  extractable text are named in a note: look at those by eye. Exit 1 on any finding. It does not
  check image ppi, colour or output intent (Acrobat Preflight does).

## Checklist

* [ ] Size, bleed, safe zone and anonymity follow the brief
* [ ] Grid and repeated items live on parent pages
* [ ] All text uses paragraph/character styles without overrides
* [ ] All images linked, up to date, effective ppi sufficient
* [ ] Preflight shows no errors; package created for handover
* [ ] PDF exported with the right preset and checked

## Limits

* InDesign does not edit images: colour, resolution and retouching are fixed at the
  source (`photoshop`).
* Colour after export depends on the profiles and output intent chosen; the screen is a
  preview only.
* Preflight finds technical problems (links, overset, fonts, resolution), not content
  errors: an outdated image version or a repeated caption passes.
* Anonymity checks on the PDF do not see metadata inside placed images (author names in
  the XMP of a PSD or JPEG) or names drawn in images: clean the source files too
  (*File > File Info* in Photoshop, or strip metadata on export).

## Pitfalls

* A name or logo in the slug, the file name or the PDF document properties (Title, Author)
  breaks anonymity in a competition entry: clear them before export.
* An image scaled up in its frame drops below the effective ppi it showed at 100 %: check
  *Effective ppi* after the last resize and fix it at the render (§5).
* A `+` after a style name means local overrides that are lost when styles are reloaded:
  clear them (§4).
* PDF/X-1a flattens transparency and converts to CMYK: use it only when the printer asks
  for it (§6).
* Bleed and crop marks in a competition upload change the page size: export trim size
  without marks unless the brief asks for them.
