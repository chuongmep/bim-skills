---
name: blender
description: "Uses Blender for AEC visualisation of models from Revit, Archicad, SketchUp or IFC. Use when the user imports FBX, OBJ, glTF or IFC-derived meshes into Blender and gets the wrong scale, flipped normals or bad shading, links or appends a building, sets up PBR materials or architectural cameras, picks Cycles or Eevee, or animates a walkthrough. Not for native IFC editing in Blender (bonsai-blenderbim) or renderer settings in depth (render-engines)."
license: MIT
compatibility: "Needs Blender."
---

# Blender for AEC

Native IFC authoring in Blender (Bonsai, formerly BlenderBIM) is covered by
`bonsai-blenderbim`. This skill is for visualisation and mesh modelling. UI names
change between releases - check your Blender version.

## Import

| Format | Use for | Watch |
|---|---|---|
| FBX | Revit, 3ds Max, Archicad exports | Scale (cm or feet sources); set *Apply Unit* / scale on import |
| OBJ | simple geometry, SketchUp | No hierarchy; materials only as MTL |
| glTF / GLB | web-ready assets, PBR materials | Best material fidelity; Y-up converted on import |
| IFC | through Bonsai, or convert to glTF/OBJ first | Render from a copy: a .blend that loaded IFC through Bonsai stays tied to the .ifc; do not save changes back to the IFC from a render file |

After import:

1. Check **Scene > Units** (metric, unit scale 1.0, length in m or mm) and measure a
   known dimension (a door).
2. **Apply scale and rotation** (Ctrl+A) so modifiers and physics behave.
3. Turn on the **Face Orientation** overlay; fix inverted faces with *Recalculate
   Outside* (Shift+N). Use *Merge by Distance* for duplicate vertices.
4. Fix shading with *Shade Smooth by Angle* / auto smooth (the method changed in 4.x).

## Organisation

* **Collections** per discipline or level (Architecture, Structure, Site, Entourage,
  Lights, Cameras). Name objects and materials clearly.
* **Link** (not append) the CAD/BIM import and heavy asset libraries from separate
  .blend files, so a model update replaces one file. Use library overrides to adjust.
* Use instances (Alt+D, collection instances, geometry nodes) for repeated trees,
  furniture and people.

## Modifiers that matter

| Modifier | Use |
|---|---|
| Bevel (small width, limit by angle) | Catches light on hard CAD edges |
| Weighted Normal | Clean shading on bevelled hard surfaces |
| Solidify | Thickness for single-face imports (glass, sheet) |
| Array / Mirror | Repeated facade elements |
| Boolean | Openings; apply before export, keep the cutter hidden |

Keep the stack non-destructive until the end.

## Materials

* Use **Principled BSDF** with PBR maps: base colour (sRGB), roughness, metallic and
  normal maps set to **Non-Color**; normal map through a *Normal Map* node.
* Map textures at real-world size (box or UV projection, scale in metres).
* Glass: thin single surface with transmission, or solidified with correct normals.
* Keep a shared material library .blend and link from it.

## Render, cameras and animation

* **Cycles** for accuracy (path tracing); **Eevee** for fast previews and animation.
  Detailed settings, denoising and sampling belong to `render-engines`.
* Cameras at eye height (about 1.6 m), focal length 24-35 mm for interiors; use
  **Shift X/Y** to keep verticals straight (two-point perspective).
* Set the camera (and viewport) *Clip Start/End* to the scene scale: a 1 cm clip start
  on a 2 km site gives z-fighting and flicker.
* Colour management: use the default view transform (AgX in recent versions) and set
  exposure, not light strength, for overall brightness.
* Walkthroughs: camera on a path (Follow Path constraint) or keyframes with smooth
  ease; render to an image sequence (PNG or EXR) and encode afterwards, so a crash
  does not lose the whole animation.

## Units

* Exports to glTF are in metres; FBX export has its own scale option. Unit checks:
  `cad-interop`.

## Pitfalls

* **FBX scale:** Revit and 3ds Max FBX often arrive in cm or feet, 100× or 30.48× off; set
  the scale on import and measure a door.
* **Unapplied scale:** objects with unapplied scale bevel, solidify and array unevenly;
  apply rotation and scale (Ctrl+A) before adding modifiers.
* **Survey coordinates:** geometry kilometres from the origin jitters in the viewport and
  renders; move the whole set to the origin together and record the offset
  (`shared-coordinates`).
* **Data maps as sRGB:** roughness, metallic and normal maps left as sRGB shade wrongly;
  set them to *Non-Color*.
* **Appending the model:** an appended import is copied into every scene file, so each
  design update must be redone in each; link it from its own .blend.

## Limits

* Blender has no BIM data outside Bonsai: FBX/OBJ/glTF imports carry geometry and
  materials, not parameters or IFC classes.
* glTF export holds only the Principled BSDF subset that glTF defines; procedural
  textures and complex node set-ups must be baked.
* Single-precision geometry: large survey coordinates jitter whatever the settings; only
  moving the set to the origin fixes it.
* Imported CAD materials rarely map cleanly; plan time to rebuild them.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
