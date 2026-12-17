---
name: render-engines
description: "Chooses and uses real-time and offline renderers for architecture - Enscape, Twinmotion, Lumion, D5 Render, V-Ray and Corona compared by host apps, live link, strengths and licence model, PBR material workflow at real-world scale, sun and sky, HDRI and IES lighting, cameras (eye height, two-point perspective), draft versus final render settings, render passes, animation, panoramas and VR, and an output checklist. Use when the user picks a renderer, sets up materials, lights or cameras, gets noisy or flat renders, or prepares stills, animations or VR for a review. Not for scene preparation in 3ds Max (3dsmax), image post-production (photoshop) or AI image generation (ai-render)."
license: MIT
---

# Render engines for architecture

Workflow: model (`revit-modeling`, `rhino-modeling`, `sketchup`, `3dsmax` scene prep) →
**renderer** → `photoshop` → `indesign`.

## 1. Choosing an engine

Version, platform, feature and pricing details change often: **check the vendor's current
terms and system requirements** before committing.

| Engine | Type | Typical hosts | Live link | Strengths | Licence model (read December 2026) |
|---|---|---|---|---|---|
| Enscape | Real-time | Revit, SketchUp, Rhino, Archicad, Vectorworks | Plug-in inside the host | Fast design reviews from BIM, VR, low learning curve | Subscription |
| Twinmotion | Real-time (Unreal) | Revit, SketchUp, Rhino, Archicad, standalone | Datasmith direct link | Landscape, animation, seasons and weather, large scenes | Subscription; free for education and for companies below a revenue threshold |
| Lumion | Real-time | Standalone, imports from most tools | LiveSync plug-ins | Large asset library, landscape, fast stills and films | Subscription |
| D5 Render | Real-time (ray-traced) | Standalone with plug-ins (SketchUp, Revit, Rhino, 3ds Max, Archicad...) | LiveSync | Quality per time on GPU, assets | Free tier plus Pro subscription |
| V-Ray | Offline (CPU/GPU) | 3ds Max, SketchUp, Rhino, Revit, others | Runs inside host; Vantage for real-time | Highest control, industry standard, render passes | Subscription |
| Corona | Offline (CPU) | 3ds Max, Cinema 4D | Inside host | Photoreal interiors with simple settings, interactive LightMix | Subscription |

Rules of thumb: design reviews and VR from BIM → real-time plug-in; marketing stills with
full control → V-Ray/Corona via `3dsmax`; landscape-heavy films → Twinmotion/Lumion/D5.
Check GPU requirements (VRAM) before choosing a real-time engine.

## 2. Materials

* Use **PBR** maps: base colour (albedo), roughness, metallic, normal, optional
  displacement and opacity. Keep albedo within physical ranges (no pure white or black).
* **Real-world scale:** set texture size in metres/mm (the local brick size, e.g. 215 mm long in the UK;
  tiles at real size); check visible repetition from the main cameras.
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

* Eye height about 1.6 m for people views; set the target at the same height for neutral views.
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
* 360° panoramas: camera at eye height, stereo only if the viewer supports it.
* VR: real-time engines with headset support; check frame rate on the target hardware.

## Output checklist

* [ ] Engine and licence confirmed for the project and team
* [ ] Materials PBR, real-world scale, named by finish
* [ ] Sun/time, HDRI and artificial lights match the design and are consistent across views
* [ ] Cameras at eye height, verticals corrected, aspect matches the layout
* [ ] Draft reviewed and approved before final render
* [ ] Final at the required pixel size with passes for post-production
* [ ] Files named `<project>_<view>_<date>_<version>`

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
