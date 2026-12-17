---
name: photoshop
description: "Post-produces architectural renders in Adobe Photoshop - render elements and passes (masks, object ID, AO, reflections, Z-depth), non-destructive adjustment layers and masks, entourage (people, trees, sky) with consistent light, perspective and scale, collage style, colour management (sRGB, Adobe RGB, CMYK proofing), resolution for print versus screen, and export. Use when the user edits a render or AI image for a board, adds people or sky, matches a set of images, or prepares images for print or screen. Not for render engine settings (render-engines), vector diagrams (illustrator) or board layout (indesign)."
license: MIT
compatibility: "Needs Adobe Photoshop."
---

# Photoshop render post-production

Workflow position: `render-engines` or `ai-render` → **Photoshop** → `indesign` (placed as
linked files). Diagrams and linework stay vector in `illustrator`.

## 1. Bring in the passes

Render at final size with the passes you will need (set them up in `render-engines`):

| Pass | Use | Blend |
|---|---|---|
| Beauty (RGB) | Base image | Normal |
| Material / object ID (mask) | Fast selections per material or object | Load as selection |
| Ambient occlusion | Contact shadows, depth in corners | Multiply, 20-50% |
| Reflection / specular | Tune glass and wet surfaces | Screen or Add |
| Lighting / self-illumination | Warm interiors at dusk | Screen |
| Z-depth | Atmospheric haze, depth of field | As mask or Lens Blur map |
| Alpha | Replace sky and background | Layer mask |

* Load passes as layers in one file (*File > Scripts > Load Files into Stack*), named by pass.
* Work in 16-bit if the source is EXR/16-bit; convert to 8-bit only at export.

## 2. Non-destructive rules

* Never paint on the beauty layer. Use **adjustment layers** (Curves, Levels, Hue/Sat, Colour
  Balance) with masks, clipped to the layer they affect.
* Convert entourage and imported images to **Smart Objects** before scaling or filtering.
* Group by role: `SKY`, `CONTEXT`, `BUILDING`, `ENTOURAGE`, `GRADE` (global look on top).
* Keep the layered `.psd`/`.psb` as master; export flattened copies only.

## 3. Entourage

* **Perspective:** draw the horizon line (camera eye height) on a guide. In an eye-level view,
  the heads of standing people sit on the horizon regardless of distance.
* **Scale:** check a person against a door (about 2.1 m) at the same depth.
* **Light:** match sun direction, shadow length and colour temperature; add a contact shadow
  (Multiply, soft brush) under every figure and tree.
* **Depth:** reduce contrast and saturation with distance; use Z-depth for haze.
* **Restraint:** people show use and scale; do not let them hide the architecture.
* **Sky:** choose a sky with the same sun position and time of day as the render; reflections
  in glass must show it too.
* **Licence:** use only entourage with a licence that allows the use (commercial, competition).
  Record the source.
* **Generative Fill / Generative Expand** (Adobe Firefly) may add sky, planting,
  entourage or extend a canvas, never change the architecture itself. Label the image as
  AI-assisted and keep the confidentiality rules (`ai-render` §1 and §7); check that the
  team's Adobe plan and Firefly terms cover commercial use of generated content.

## 4. Collage style

* Decide the style once for the set: flat colours, paper textures, cut-out people, limited
  palette. Keep it identical across all images of the project.
* Build it from adjustment layers and textures in Multiply/Overlay, not by repainting.

## 5. Colour and resolution

| Output | Colour space | Resolution | Format |
|---|---|---|---|
| Screen, web, slides | sRGB | Pixel size of the display (e.g. 3840 px wide for 4K) | JPEG (quality 10-12) or PNG |
| Inkjet board print | Adobe RGB or sRGB per printer | 150-300 ppi at final size | TIFF or PSD, linked in InDesign |
| Offset print | Keep RGB master; let InDesign or the printer convert to the printer's CMYK profile | 300 ppi at final size | TIFF |

* Calibrated monitor; *View > Proof Colors* with the printer's profile before sign-off.
* Pixels needed = print size (inches) × ppi. A 841 mm (A1 width, 33.1 in) image at 150 ppi needs
  about 5000 px; set the render size from this, do not upscale afterwards.
* Embed the colour profile on export.

## Checklist

* [ ] Passes loaded and named; master kept layered (16-bit where possible)
* [ ] All edits via adjustment layers, masks and Smart Objects
* [ ] Entourage matches horizon, scale, light direction and has contact shadows
* [ ] Entourage and sky licences recorded
* [ ] Style and grade consistent across the set (shared grade group or preset)
* [ ] Colour space and pixel size match the output; profile embedded

## Pitfalls

* In an eye-level view, standing people of different heights still have their heads on the
  horizon line: figures placed by eye at varying head heights break the perspective (§3).
* A sky whose sun direction or time of day differs from the render's shadows looks pasted
  on; glass reflections must show the same sky (§3).
* Converting the master to CMYK in Photoshop loses colours for every later use: keep the
  RGB master and convert at the printer's profile (§5).
* Upscaling a render that is too small for the print blurs it: compute pixels = inches ×
  ppi and render at that size (§5).
* Grading in 8-bit bands smooth skies and gradients: stay in 16-bit until export (§1).
