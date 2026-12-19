---
name: ai-render
description: "Guides AI-assisted rendering of architecture from model screenshots, line drawings and sketches - tool choice (Stable Diffusion and FLUX img2img with ControlNet depth, canny and lineart, ComfyUI workflows, AI features built into renderers, commercial AI render services such as Veras), keeping geometry faithful with control images and denoise strength, prompt structure for architecture, consistency across a set (seeds, reference images, style models), model licences (SDXL, SD 3.x, FLUX.1, FLUX.2), control_overlay.py to measure how well an AI image keeps the design lines, and honesty, IP, licensing and client-confidentiality rules. Use when the user wants AI images or style variations from a 3D view or sketch, gets AI images that change the design, needs a consistent AI image set, or asks whether an AI image can be used in a presentation. Not for physically based rendering (render-engines), daylight evidence (daylight-solar) or retouching (photoshop)."
license: MIT
compatibility: "control_overlay.py needs uv and Python 3.10+; dependencies install on first run."
---

# AI-assisted rendering

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

AI images are fast for **early design mood and options**. They are not a measured
representation of the design; physically based renders (`render-engines`) remain the
reference for final images.

## 1. Before you start: confidentiality and licence

* **Do not upload confidential client projects, unpublished competition entries or site
  photos to public or cloud AI services without written permission.** Check the service's
  terms on data retention and training use; prefer local tools (Stable Diffusion/ComfyUI on
  an office machine) or enterprise accounts with no-training terms.
* Check the model's licence (commercial use allowed?) and the service's terms on output
  ownership. Record the model and version used.
* Do not prompt with living artists' or other architects' names to copy their style for
  client work.

## 2. Tools

Decision rule: any step that must **keep the geometry** (design review, options on a fixed
massing) runs locally on SDXL or FLUX with ControlNet in ComfyUI, where you control
denoise, control weights and the seed. Cloud services (Veras for Revit/SketchUp/Rhino,
Krea, Midjourney, Adobe Firefly) are for mood and early options on data that is not
confidential. AI features inside renderers (D5 Render, Enscape and others) keep the 3D
geometry and only restyle atmosphere, entourage or resolution; their names change per
release. Save the ComfyUI workflow `.json` with each image.

Base models and licences (last verified: 2026-12-17 on the Hugging Face model cards;
check the licence file of the exact version you download):

| Model | Licence for the weights | Outputs |
|---|---|---|
| SDXL 1.0 | CreativeML Open RAIL++-M: commercial use allowed, with use restrictions | Yours |
| Stable Diffusion 3.x | Stability AI Community Licence: free below USD 1 M annual revenue, enterprise licence above (last verified: 2026-12-19) | Yours |
| FLUX.1 [schnell] | Apache-2.0 | Yours |
| FLUX.1 [dev] | FLUX [dev] Non-Commercial Licence; commercial hosting needs a BFL licence | May be used commercially, per its licence |
| FLUX.2 [dev] (32 B parameters) | FLUX Non-Commercial Licence | Model card: outputs may be used for personal, scientific and commercial purposes, as the licence describes |
| FLUX.2 [klein] 4B | Apache-2.0 | Yours |
| FLUX.2 [klein] 9B | FLUX Non-Commercial Licence | As for FLUX.2 [dev] |

The non-commercial licences restrict the **weights** (hosting a service, building a
product, commercial fine-tunes); the model cards say outputs may be used commercially,
but people read the licence text differently: read it, or ask the firm's counsel, before
client work. Other open-weight models (Qwen-Image, newer SD releases) were not checked:
apply the same licence check to the exact version before use.

VRAM, from the model cards: FLUX.2 [klein] 4B fits in about 13 GB (RTX 3090 / 4070 and
up); FLUX.2 [dev] is a 32 B model that the card runs 4-bit quantised on a 24-32 GB
consumer card (RTX 4090 / 5090). Measure SDXL and FLUX.1 on your own card with your
ControlNets loaded; ControlNets and upscalers add to the base model's memory.

Minimum ComfyUI graph for faithful design images:

1. *Load Checkpoint* (model, CLIP, VAE) and two *CLIP Text Encode* nodes (prompt, negative).
2. *Load Image* for the base render, then *VAE Encode* (img2img latent).
3. *Load Image* for each control pass (depth, lineart), *Load ControlNet Model* per pass,
   and *Apply ControlNet* chained, with the weights and end step from §3.
4. *KSampler* with the seed fixed and **denoise** from §3.
5. *VAE Decode*, then *Save Image* (the workflow is embedded in the PNG).

## 3. Keeping geometry faithful

* Export **control images** from the model at the final camera: depth, lineart or
  Make2D/hidden-line view, and optionally a material ID (segmentation) pass.
* **Depth must be normalised** (near = bright, far = dark, 0-1 over the scene), not a raw
  Z-pass in metres. Check by eye: the object nearest the camera must be white.
* **ControlNets must match the base model family:** SD1.5 ControlNets do not work on
  SDXL, SDXL ControlNets do not work on FLUX. A mismatch can still produce an image with
  the control silently ignored and no error: test by turning the control on and off.
* **Change one part only with inpainting:** to change facade materials, planting or sky,
  inpaint with a mask from the material-ID pass instead of img2img on the whole image.
  Pixels outside the mask stay as rendered.
* Use img2img with a clean base render or screenshot plus ControlNet; set:

| Parameter | Faithful (design review) | Loose (mood) |
|---|---|---|
| Denoise strength | 0.25-0.45 | 0.6-0.8 |
| ControlNet weight | 0.8-1.0 | 0.4-0.6 |
| Control end step | 1.0 | 0.5-0.7 |

* Compare output against the control image: openings, floor count, roof form and
  structure must match. Reject images that change the design. Measure it:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/ai-render/scripts/control_overlay.py ai.png lineart.png --overlay check.png
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/ai-render/scripts/control_overlay.py ai.png lineart.png --tolerance-px 4 --min-recall 0.8 --format json
  ```

  It finds edges in the AI image and reports `line_recall` (share of design line pixels
  with a parallel AI edge within `--tolerance-px`), `chance_recall` (the recall texture
  alone would give there) and `corrected_recall` (what is left: 1 = all lines kept, 0 = no
  better than noise). It exits 1 when `corrected_recall` is below `--min-recall` (default
  0.7). `extra_edges` (share of AI edges with no design line near them) shows invented
  detail, and the overlay marks lost lines in red. Calibrate `--min-recall` on images the
  team has accepted and on one of another design, which must fail. The metric cannot tell a moved window from a moved shadow; a person
  still reviews the overlay.

## 4. Prompt structure

`[view and subject] , [architecture and materials] , [context and site] , [light and time] , [camera and lens] , [style]`

Example: *eye-level street view of a four-storey timber housing block, vertical larch
cladding, recessed balconies, tree-lined street, overcast morning light, 35 mm lens,
photographic*. Negative prompt: extra floors, distorted windows, text, watermark, people
cut off.

* Describe what is in the design; do not let the prompt add elements that are not there.

## 5. Consistency across a set

* Fix the **seed**, model, sampler, steps, CFG and resolution for the set; change only the
  control image and view-specific words.
* Use reference-image methods (IP-Adapter or the tool's style reference) for one look.
* Log settings per image: ComfyUI embeds them in PNG metadata; otherwise fill
  [assets/ai_image_log.csv](assets/ai_image_log.csv) (image, model and file hash, seed,
  sampler, steps, CFG, denoise, ControlNets with weights, prompt, `corrected_recall`, reviewer).
* Upscale and grade all images together in `photoshop`.

## 6. Video

AI animation (image-to-video from a still, or restyling a walkthrough) is out of scope
here: the models change fast and drift frame to frame, which breaks geometry. Render
animation in the 3D engine (`render-engines`); if a client asks for AI video, apply the
same licence, data and labelling rules as for stills and check every frame against the
model.

## 7. Honesty rules

* **Label** AI-generated or AI-assisted images on boards and slides (e.g. "AI-assisted
  visualisation, illustrative").
* Do not misrepresent the design, materials, site, views, neighbours, daylight or planning
  constraints. No AI images in planning or statutory submissions unless the authority
  accepts them and they are verified against the model.
* Follow competition rules on AI imagery; some forbid or restrict it.

## Limits

* AI images do not keep measurable dimensions, floor-to-floor heights or window rhythm;
  even a passing overlay is not a measured drawing.
* Never evidence for views, shadows, daylight or overlooking: use `daylight-solar` and
  verified views. Text and signage in AI images are nearly always wrong.
* Results are not reproducible across model versions, samplers or hardware even with the
  same seed; keep the image, not just the settings.
* Copyright in purely AI-generated images may not exist or may not be registrable in
  some jurisdictions: check the local rules before promising exclusive rights.
* `control_overlay.py` compares edges in 2D; it needs the AI image at the control
  image's aspect ratio and cannot judge materials, colour or depth.

## Checklist

* [ ] Permission to use the project data with this tool; terms checked
* [ ] Model licence allows the use; model and version recorded
* [ ] Control images from the approved camera; geometry checked by overlay
* [ ] Seed and settings logged; set looks consistent
* [ ] Images labelled as AI-assisted; nothing misrepresented

## Pitfalls

* Denoise above about 0.5 lets the model redraw openings, floor count and roof form even
  with ControlNet: keep the faithful values in §3 and check every image by overlay.
* Control images exported from another camera, crop or resolution than the base render
  shift the geometry: export depth and lineart from the same saved view and pixel size.
* FLUX [dev] weights (FLUX.1 and FLUX.2) and FLUX.2 [klein] 9B are non-commercial:
  offering them as a hosted service to clients needs a BFL licence, even though outputs
  may be used (§2). FLUX.2 [klein] 4B is Apache-2.0.
* AI upscalers and "enhance" passes invent detail (mullions, joints, railings): check the
  upscaled image against the model, not only the first output.
* Changing model version, sampler or seed halfway through a set breaks its look; log the
  settings per image (§5).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
