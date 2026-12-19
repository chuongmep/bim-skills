---
name: render-engines
description: "Chooses and uses real-time and offline renderers for architecture - Enscape, Twinmotion, Lumion, D5 Render, V-Ray, Chaos Vantage and Corona compared by host apps, live link, strengths and licence model, PBR material workflow at real-world scale, sun and sky, HDRI and IES lighting, cameras (eye height, two-point perspective), draft versus final settings for rasterised and path-traced output, GPU memory (VRAM) and live-link limits, render farms, render passes, animation without flicker, panoramas and VR, and an output checklist. Use when the user picks a renderer, sets up materials, lights or cameras, gets noisy or flat renders, or prepares stills, animations or VR for a review. Not for scene preparation in 3ds Max (3dsmax), image post-production (photoshop), AI image generation (ai-render) or daylight and illuminance studies (daylight-solar)."
license: MIT
---

# Render engines for architecture

Workflow: model (`revit-modeling`, `rhino-modeling`, `sketchup`, `3dsmax` scene prep) →
**renderer** → `photoshop` → `indesign`.

## 1. Choosing an engine

Version, platform, feature and pricing details change often: **check the vendor's current
terms and system requirements** before committing.

| Engine | Type | Typical hosts | Live link | Strengths | Licence model |
|---|---|---|---|---|---|
| Enscape | Real-time | Revit, SketchUp, Rhino, Archicad, Vectorworks | Plug-in inside the host | Fast design reviews from BIM, VR, low learning curve | Subscription |
| Twinmotion | Real-time (Unreal) | Revit, SketchUp, Rhino, Archicad, standalone | Datasmith direct link | Landscape, animation, seasons and weather, large scenes | Free for students, educators, hobbyists and companies under USD 1 M annual gross revenue; paid seat above that. Since 2026-05-27 the Unreal Subscription no longer includes Twinmotion (Epic blog update, last verified: 2026-12-17; seat price not confirmed on a current Epic page) |
| Lumion | Real-time | Standalone, imports from most tools | LiveSync plug-ins | Large asset library, landscape, fast stills and films | Subscription only (Pro and View, named or floating); perpetual keys no longer sold; the Studio bundle was discontinued on 2026-07-27, existing Studio holders keep access (Lumion support FAQ, last verified: 2026-12-17) |
| D5 Render | Real-time (ray-traced) | Standalone with plug-ins (SketchUp, Revit, Rhino, 3ds Max, Archicad...) | LiveSync | Quality per time on GPU, assets | Free tier plus Pro subscription |
| V-Ray | Offline (CPU/GPU) | 3ds Max, SketchUp, Rhino, Revit, others | Runs inside host; Vantage for real-time | Highest control, industry standard, render passes | Subscription |
| Corona | Offline (CPU) | 3ds Max, Cinema 4D | Inside host | Photoreal interiors with simple settings, interactive LightMix | Subscription |

Enscape, D5, V-Ray and Corona licence terms were not re-checked on 2026-12-17: read the
vendor page before you commit a team.

Rules of thumb: design reviews and VR from BIM → real-time plug-in; marketing stills with
full control → V-Ray/Corona via `3dsmax`; landscape-heavy films → Twinmotion/Lumion/D5.

* **VRAM decides real-time engines.** A scene larger than the GPU memory crashes, drops
  textures or falls back to slow shared memory. Load the largest scene (all links, full
  vegetation) on the weakest team machine and watch dedicated GPU memory (Task Manager
  or GPU-Z) before you commit.
* **Live links sync geometry and materials by name.** Renaming a material or layer in the
  host breaks the mapping; linked models (Revit links, worksessions) appear only if the
  engine's link supports them: test with the real project structure.
* **Render farms and cloud rendering** (Chaos Cloud, third-party farms) shorten finals
  and animations, but the project files leave the office: check the client's
  confidentiality terms first, and pack assets (missing textures and proxies are the
  usual failed job).

## 2. Materials

* Use **PBR** maps: base colour (albedo), roughness, metallic, normal, optional
  displacement and opacity. Keep albedo within physical ranges: about 30-240 in 8-bit
  sRGB (about 0.04-0.9 linear) is the common PBR convention, not a standard; fresh snow
  is near the top, charcoal near the bottom. Pure white or black makes light bounce wrongly.
* **Real-world scale:** set texture size in metres/mm (the local brick format, tiles at
  their real size); check visible repetition from the main cameras.
* Map materials by **host material or layer name** so updates from the live link keep them.
  Name them as the finish schedule.
* Glass: thin single-surface or thickness as the engine expects; correct IOR and no back faces.

## 3. Lighting

| Light | Use | Rule |
|---|---|---|
| Sun and sky | Exterior, daylight interiors | Real location, north and date/time; match the design story |
| HDRI | Image-based environment and reflections | Match HDRI sun to the engine sun or use HDRI sun only |
| IES profiles | Artificial lights from manufacturers | Real fittings and lumen output; physical exposure |
| Emissive materials | Screens, strips, signage | Not a replacement for real lights |

* Use physical exposure (EV, ISO, shutter) or auto-exposure consistently across a set.
* White balance per view type (daylight about 6500 K, warm interior about 3000 K).
* Colour management: pick one view transform (ACES, AgX or Filmic, as the engine offers)
  and keep it identical across a set. Save passes for post-production as linear EXR
  (16- or 32-bit float), not tone-mapped JPEG or PNG, so `photoshop` grades them in 16-bit.

## 4. Cameras

* Eye height about 1.6 m for people views; set the target at the same height for neutral
  views. This horizon is what `photoshop` uses to place people.
* **Two-point perspective:** keep verticals vertical (vertical tilt/shift correction).
* Focal length: 24-35 mm for exteriors and interiors, avoid wider than about 18 mm except for
  deliberate effects. Use 3:2 or 16:9 to match the board/slide frame.
* Save named views per camera with its time of day and exposure.

## 5. Drafts versus finals

| Setting | Draft | Final |
|---|---|---|
| Resolution | 25-50% of final | Final pixel size from the board (see `photoshop`) |
| Samples / quality / noise limit | Low | Engine's high preset or noise threshold |
| Denoiser | On | On, but check for smeared textures |
| Passes | None | Masks, AO, reflections, Z-depth, alpha for `photoshop` |
| Assets | Proxies, low LOD | Full detail near camera |

Setting names and starting values per engine (V-Ray, Corona, Enscape, Twinmotion, Lumion,
D5): [references/engines.md](references/engines.md).

## 6. Animation, panoramas, VR

* Animation: plan the path in plan view, slow camera speed (walking about 1.2-1.5 m/s),
  fixed frame rate (25 or 30 fps), and render a low-quality preview first.
* Motion blur: a 180° shutter (exposure 1/(2 × fps), 1/50 s at 25 fps) looks natural;
  without blur, fast pans strobe.
* Flicker: GI caches computed per frame with too few samples flicker. Use the engine's
  animation GI mode (for example Corona's UHD cache *Animation* precision; in V-Ray check
  the light-cache and GI settings the docs give for moving cameras and moving objects) and
  test 2-3 seconds at final quality before the full run.
* 360° panoramas: camera at eye height, stereo only if the viewer supports it.
* VR: real-time engines with headset support; check frame rate on the target hardware.

## Output checklist

* [ ] Engine and licence confirmed for the project and team
* [ ] Materials PBR, real-world scale, named by finish
* [ ] Sun/time, HDRI and artificial lights match the design and are consistent across views
* [ ] Cameras at eye height, verticals corrected, aspect matches the layout
* [ ] Draft reviewed and approved before final render
* [ ] Final at the required pixel size with passes for post-production
* [ ] Files named by the project's naming convention (`naming-convention`), for example
  project, view, date and version

## Limits

* A render is not a lighting simulation: real-time engines approximate light transport,
  and even path tracers are tuned to look right, not to report lux. Never use a render to
  prove illuminance, daylight factor or glare (`daylight-solar`).
* AI denoisers and upscalers can invent or smear detail (joints, mullions, text): judge
  finals at 100 %.
* Live links do not carry everything: parameters, phasing, design options and linked
  models may be missing or simplified, depending on the engine version.
* Real-time output quality is capped by the GPU; a scene that fits one machine may not
  fit another.

## Pitfalls

* A texture left at the default tile size makes bricks and tiles the wrong size: set the
  real-world dimension and check repetition from the main cameras (§2).
* An HDRI sun and the engine sun pointing different ways give two sets of shadows: match
  them or use one (§3).
* The denoiser smears fine textures (wood grain, fabric, small joints): check final
  renders at 100 % (§5).
* Draft and final presets, or auto and manual exposure, mixed in one set look
  inconsistent side by side: one preset per set ([references/engines.md](references/engines.md)).
* Passes saved as tone-mapped JPEG or PNG lose highlight data: save linear EXR (§3).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
