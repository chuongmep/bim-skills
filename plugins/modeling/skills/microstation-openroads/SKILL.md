---
name: microstation-openroads
description: "Works in Bentley MicroStation, OpenBuildings Designer and OpenRoads Designer, and shares models through iTwin and iModels. Use when the user sets up WorkSpaces, WorkSets, DGNLibs or seed files, attaches references (coincident world, live nesting, working units), uses item types or sheet models, builds OpenRoads terrain and corridors, publishes with iTwin Synchronizer, or exports Bentley models to IFC. Not for road design criteria (alignment-corridor, earthworks), IFC 4.3 schemas (ifc-infrastructure) or Civil 3D (civil3d)."
license: MIT
compatibility: "Needs Bentley MicroStation or OpenRoads Designer."
---

# MicroStation, OpenBuildings and OpenRoads

Bentley names releases by year: MicroStation 2025 (version 25.00) and 2026 (26.0;
2026.2 is the latest update, with 2027 announced), OpenRoads Designer 2025 and 2026
(last verified: 2026-12-17, docs.bentley.com and Bentley blog). Older files and guides say
CONNECT Edition (10.x). Menus move between releases; check the organisation's WorkSpace
before applying the details below.

## MicroStation foundations

| Concept | Rule |
|---|---|
| **WorkSpace / WorkSet** | Organisation standards live in the WorkSpace; project settings in the WorkSet. Never edit standards in a project file |
| **DGNLib** | Levels, text styles, dimension styles, element templates, display styles and item types come from DGNLibs, not local copies |
| **Seed file** | Start every DGN from the project seed (units, GCS, global origin) |
| **Levels** | Use the standard levels only; control appearance by level (ByLevel), not by overrides |
| **Models** | One file holds several models: 3D design models for the model, 2D drawing models, and **sheet models** for print |
| **References** | Attach other DGNs, DWGs, IFCs or point clouds by reference; set the nesting depth and *live nesting* deliberately |
| **Item types** | Attach structured data to elements; they export as properties |
| **GCS** | Set the geographic coordinate system and check it before referencing survey data (`shared-coordinates`) |

* Reference by **coincident world** where possible, so files line up without
  manual moves.
* Use **saved views** and **display styles** to produce drawings and sheets from the
  model (drawing seeds, callouts), not separate 2D redraws.

## OpenBuildings Designer

* Building elements (walls, slabs, doors, windows, beams, columns) come from the
  **catalogue** and **datagroup** system: types and their properties are defined in
  the dataset, not per element.
* Set up floors (floor manager) and grids first; place elements relative to floors.
* Use separate DGNs per discipline and floor zone, joined by references.
* Generate plans, sections and schedules from the model with the dynamic views.

## OpenRoads Designer (high level)

1. **Terrain:** build terrain models from survey (points, breaklines, point clouds);
   keep the existing terrain in its own file, read-only by reference.
2. **Geometry:** horizontal and vertical alignments as civil geometry with rules;
   design criteria come from `alignment-corridor`.
3. **Templates and corridors:** templates from the standard template library; corridors
   apply them along alignments with superelevation and target aliasing.
4. **Earthworks, quantities and cross sections** from the corridor (`earthworks`).
5. Use **feature definitions** from the standards so every line, surface and solid
   has the right symbology and properties.

* Civil geometry is rule-based: editing its graphics with plain MicroStation tools breaks
  the rules. Edit through the civil tools or the element's properties.
* Files carry civil data written by one product version; state one OpenRoads version for
  the whole WorkSet, because a file saved by a newer release may not open in an older one
  (detail per release unverified).

## Sharing: iTwin and iModels

* An **iModel** is a read-mostly, versioned database of the project, hosted on the
  **iTwin Platform** (iModels API; the older iModelHub API is deprecated and being retired, so do not
  start new work on it). Connectors, run
  through **iTwin Synchronizer** (desktop client or portal) or the Synchronization API,
  bring DGN, DWG, RVT and IFC in and update the iModel on each change.
* Use iModels for review, clash and digital-twin use; keep authoring in the DGNs.
* Map the connector jobs to the WorkSet folders and run them on a schedule.
* ProjectWise (if used) manages the files; keep references relative to it.

## IFC exchange

1. Export IFC from OpenBuildings (IFC2x3 or IFC4) or OpenRoads (IFC 4.3 for roads;
   which entities are written depends on the release, so check the file) with the
   organisation's mapping.
2. Map item types and datagroup properties to property sets; set the georeferencing.
3. Import received IFC as a **reference**, not as converted elements, unless you need
   to edit them.
4. Before sharing, check the exported IFC with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Units

* Check working units (master unit, sub unit, resolution) in the seed file; a reference
  attached with a different unit setting shows at the wrong size. US projects: survey vs
  international foot (`cad-interop`).

## Pitfalls

* **Local copies of standards:** levels, styles or item types edited in a project DGN
  instead of the DGNLib drift from the standard and miss WorkSpace updates.
* **Symbology overrides:** colour or weight set on elements instead of ByLevel breaks the
  print and display standards.
* **Deep live nesting** pulls unwanted references into exports and clash runs, sometimes
  twice; set the nesting depth on purpose.
* **Wrong seed:** a DGN not started from the project seed has the wrong working units,
  GCS or global origin, so references and survey data land at the wrong size or place.
* **Converting received IFC** into native elements when a reference would do leaves you
  with copies that no longer follow the author's updates.

## Limits

* iModels are for review, clash and digital twins; authoring stays in the DGNs, and a
  change made only in an iModel is not written back.
* Civil rules survive only inside OpenRoads; DGN or DWG for others carries graphics, and
  IFC 4.3 carries what the release maps.
* Reference live nesting has no per-reference filter for exports beyond the depth setting.
* A mixed-version team breaks civil data; one version per WorkSet.

## Resources

iTwin.js and iModel tools: [references/resources.md](references/resources.md).
