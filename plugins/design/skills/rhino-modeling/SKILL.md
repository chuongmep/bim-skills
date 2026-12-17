---
name: rhino-modeling
description: "Models architecture in Rhino as a design tool (not code) - units and absolute tolerance, layer structure and naming, choosing NURBS, mesh or SubD, clean closed polysurfaces, blocks and worksessions, Make2D for plans, sections and axonometrics, and exporting to Illustrator (AI, DWG, PDF), to render engines and to BIM. Use when the user starts or cleans up a Rhino model, gets open or bad objects, needs drawings from a 3D model, or hands a Rhino model to Illustrator, a renderer or Revit. Not for scripting RhinoCommon (rhino-api), Grasshopper definitions (grasshopper) or live Revit links (rhino-inside-revit)."
license: MIT
compatibility: "Needs Rhino (version 8 recommended)."
---

# Rhino modelling for architecture

## 1. Units and tolerance (set before modelling)

| Scale of project | Units | Absolute tolerance | Angle tolerance |
|---|---|---|---|
| Building, interiors, details | mm | 0.01-0.1 mm | 0.5-1° |
| Building in metres | m | 0.0001-0.001 m | 0.5-1° |
| Urban, site | m | 0.001-0.01 m | 1° |

* Start from an office template (`.3dm`) with units, tolerance, layers and display modes set.
* Changing tolerance later does not repair existing geometry. Imported files at another
  tolerance cause failed joins and booleans: re-check them (`What`, `ShowEdges`).
* Model near the origin at real scale; place the project in world coordinates via
  `shared-coordinates` rules on export, not by modelling at large coordinates.

## 2. Layers and naming

* Hierarchy by building element, then state: `A-WALL::EXT`, `A-SLAB`, `A-GLAZ`, `S-COLM`,
  `L-TOPO`, `X-CONTEXT`, `Z-REF` (imports, locked).
* Layer colour and print width follow the drawing convention used for Make2D and Illustrator.
* Assign render materials **by layer**, so renderers and exports map cleanly.
* Name important objects and add user text for later export to BIM; the keys and the
  rest of the handover checklist live in `rhino-api` (Handover to BIM), checked with its
  `rhino_inspect.py`.

## 3. Geometry type

| Use | Choose | Why |
|---|---|---|
| Walls, slabs, facades, precise forms | NURBS polysurfaces | Exact, clean edges, good for Make2D and fabrication |
| Free-form shells, organic massing | SubD, convert to NURBS at the end (`ToNURBS`) | Easy editing, smooth continuity |
| Scans, terrain, imported context, render assets | Mesh | Light, but no exact edges or booleans |

* Do not mix: convert deliberately and keep the source on a hidden layer.

## 4. Clean, closed solids

* Model elements as **closed polysurfaces** (`Join`, then `What` says "closed solid
  polysurface"). Check `ShowEdges` > naked edges; fix with `JoinEdge`, `MergeAllFaces`,
  `RebuildEdges` or by remodelling the face.
* Run `SelBadObjects` and `Check`; fix or rebuild before booleans.
* `Cap` planar holes; avoid tiny sliver faces from loose booleans.
* Normals out (`Dir`, `Flip`) for meshes and render export.

## 5. Blocks and large models

* Use **blocks** for repeated elements (windows, panels, furniture); edit once with
  `BlockEdit`. Prefer linked blocks for shared library items.
* Split large projects with **worksessions** (context, structure, facade) instead of one
  heavy file; purge unused blocks, layers and materials (`Purge`).

## 6. Make2D for drawings

* Set a named view (plan with clipping plane, section, axonometric) before `Make2D`; keep
  *Maintain source layers* on so lines land on predictable layers.
* Use clipping planes and *Show hidden lines* on their own layer for beyond/overhead lines.
* Output to a dedicated `M2D::<view>` layer; never edit the 3D source to fix a 2D line.
* Rhino 8 also offers live section and hatch styles for clipping planes.

## 7. Exports

| Target | Format | Notes |
|---|---|---|
| Illustrator | AI or PDF (vector), DWG for layer-heavy drawings | Export at 1:1 or a set scale; layers preserved. Graphics in `illustrator` |
| AutoCAD | DWG with an export scheme (units, layers) | See `cad-interop` |
| Renderers | Live link plug-in or FBX/OBJ by layer | Settings in `render-engines` |
| Revit / BIM | Rhino.Inside.Revit, or DirectShape/SAT/3DM import | Live mapping in `rhino-inside-revit`; scripting in `rhino-api` |
| IFC | A plug-in: Rhino 8 has no built-in IFC import or export (McNeel import/export index, read December 2026). VisualARQ, BEAM IFC or GeometryGym | Classes and properties per object, set as in `rhino-api` (Handover to BIM) |

## Units

* Set units and absolute tolerance before modelling; changing units later rescales or
  reinterprets geometry, so choose deliberately.
* General unit rules (SI output, unit scales): `ifc`.

## Checklist

* [ ] Units and tolerance set from the template before modelling
* [ ] Every object on a named layer; no geometry on `Default`
* [ ] Solids closed, no bad objects, normals correct
* [ ] Repeated elements are blocks; file purged
* [ ] Make2D output on its own layers, scale stated
* [ ] Export settings (units, scale, layers) checked in the receiving app

## Pitfalls

* Changing the tolerance later does not repair existing geometry, and imported files made
  at another tolerance fail joins and booleans: re-check them with `What` and `ShowEdges`.
* Modelling at large world coordinates loses precision in Rhino and in every export:
  model near the origin and place the project on export (§1).
* Fixing a Make2D line by editing the 3D source changes the model for every other view:
  fix the 2D output on its `M2D::<view>` layer (§6).
* Rhino 8 has no built-in IFC import or export: plan the plug-in (VisualARQ, BEAM IFC or
  GeometryGym) before promising an IFC deliverable (§7).
* Render materials assigned per object instead of by layer are lost or remapped by
  live-link renderers (§2).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
