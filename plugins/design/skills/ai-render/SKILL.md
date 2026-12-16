---
name: ai-render
description: Guides AI-assisted rendering of architecture from model screenshots, line drawings and sketches - tool choice (Stable Diffusion with ControlNet depth, canny and lineart, ComfyUI workflows, AI features built into renderers, commercial AI render services), keeping geometry faithful with control images and denoise strength, prompt structure for architecture, consistency across a set (seeds, reference images, style models), and honesty, IP, licensing and client-confidentiality rules. Use when the user wants AI images or style variations from a 3D view or sketch, gets AI images that change the design, needs a consistent AI image set, or asks whether an AI image can be used in a presentation. Not for physically based rendering (render-engines) or retouching (photoshop).
---

# AI-assisted rendering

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

| Tool | Control | Notes |
|---|---|---|
| Stable Diffusion + ControlNet | High (depth, canny, lineart, normal, segmentation) | Local or cloud; needs a capable GPU (check VRAM needs per model) |
| ComfyUI | Highest; node graphs, saved workflows | Save the workflow `.json` with the image for repeatability |
| AI features in renderers (check your engine's current version) | Medium; usually style/entourage/upscale on top of the 3D render | Geometry stays from the 3D scene |
| Commercial AI render services | Low to medium; simple UI | Check data use, output rights and confidentiality first |

## 3. Keeping geometry faithful

* Export **control images** from the model at the final camera: depth (Z-pass), lineart or
  Make2D/hidden-line view, and optionally a material ID (segmentation) pass.
* Use img2img with a clean base render or screenshot plus ControlNet; set:

| Parameter | Faithful (design review) | Loose (mood) |
|---|---|---|
| Denoise strength | 0.25-0.45 | 0.6-0.8 |
| ControlNet weight | 0.8-1.0 | 0.4-0.6 |
| Control end step | 1.0 | 0.5-0.7 |

* Compare output against the control image (overlay at 50%): openings, floor count, roof
  form and structure must match. Reject images that change the design.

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
* Log settings per image (ComfyUI embeds them in PNG metadata; keep a sheet otherwise).
* Upscale and grade all images together in `photoshop`.

## 6. Honesty rules

* **Label** AI-generated or AI-assisted images on boards and slides (e.g. "AI-assisted
  visualisation, illustrative").
* Do not misrepresent the design, materials, site, views, neighbours, daylight or planning
  constraints. No AI images in planning or statutory submissions unless the authority
  accepts them and they are verified against the model.
* Follow competition rules on AI imagery; some forbid or restrict it.

## Checklist

* [ ] Permission to use the project data with this tool; terms checked
* [ ] Model licence allows the use; model and version recorded
* [ ] Control images from the approved camera; geometry checked by overlay
* [ ] Seed and settings logged; set looks consistent
* [ ] Images labelled as AI-assisted; nothing misrepresented

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
