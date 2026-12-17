---
name: ai-render
description: "Guides AI-assisted rendering of architecture from model screenshots, line drawings and sketches - tool choice (Stable Diffusion with ControlNet depth, canny and lineart, ComfyUI workflows, AI features built into renderers, commercial AI render services), keeping geometry faithful with control images and denoise strength, prompt structure for architecture, consistency across a set (seeds, reference images, style models), and honesty, IP, licensing and client-confidentiality rules. Use when the user wants AI images or style variations from a 3D view or sketch, gets AI images that change the design, needs a consistent AI image set, or asks whether an AI image can be used in a presentation. Not for physically based rendering (render-engines) or retouching (photoshop)."
license: MIT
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
| Stable Diffusion + ControlNet | High (depth, canny, lineart, normal, segmentation) | Local or cloud; needs a capable GPU (see VRAM below) |
| ComfyUI | Highest; node graphs, saved workflows | Save the workflow `.json` with the image for repeatability |
| AI features in renderers (D5 Render, Enscape and others) | Medium; usually style, atmosphere, entourage or upscale on top of the 3D render | Geometry stays from the 3D scene; feature names change per release |
| Commercial services (examples: Veras plug-in for Revit/SketchUp/Rhino, Krea, Midjourney, Adobe Firefly) | Low to medium; simple UI | Check data use, output rights and confidentiality first |

Base models and licences (read December 2026; check the licence file of the exact version):

| Model | Licence for the weights | Outputs |
|---|---|---|
| SDXL 1.0 | CreativeML Open RAIL++-M: commercial use allowed, with use restrictions | Yours |
| Stable Diffusion 3.x | Stability AI Community Licence: free below USD 1 M annual revenue, enterprise licence above | Yours |
| FLUX.1 [schnell] | Apache-2.0 | Yours |
| FLUX.1 [dev] | Non-commercial for the model; commercial hosting needs a BFL licence | May be used commercially, per its licence |

Newer open-weight image models appear every few months: check for them, and apply the
same licence check to the exact version before use.

Rough VRAM for 1024 px images: SDXL 8 GB (12 GB comfortable), FLUX.1 12 GB with fp8
weights, 24 GB at full precision (community figures, unverified).

Minimum ComfyUI graph for faithful design images:

1. *Load Checkpoint* (model, CLIP, VAE) and two *CLIP Text Encode* nodes (prompt, negative).
2. *Load Image* for the base render, then *VAE Encode* (img2img latent).
3. *Load Image* for each control pass (depth, lineart), *Load ControlNet Model* per pass,
   and *Apply ControlNet* chained, with the weights and end step from §3.
4. *KSampler* with the seed fixed and **denoise** from §3.
5. *VAE Decode*, then *Save Image* (the workflow is embedded in the PNG).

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
* FLUX.1 [dev] weights are non-commercial: offering it as a hosted service to clients
  needs a BFL licence, even though its outputs may be used (§2).
* AI upscalers and "enhance" passes invent detail (mullions, joints, railings): check the
  upscaled image against the model, not only the first output.
* Changing model version, sampler or seed halfway through a set breaks its look; log the
  settings per image (§5).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
