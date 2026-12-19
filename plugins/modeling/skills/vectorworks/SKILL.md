---
name: vectorworks
description: "Models and documents in Vectorworks Architect and Landmark to a BIM standard. Use when the user sets up a Vectorworks template (classes, design and sheet layers, stories), models with wall and slab styles, builds worksheets or data tags, maps data for IFC in the Data Manager, exports IFC, uses Project Sharing or Marionette, or builds a site model with hardscapes and plants in Landmark. Not for Archicad or Revit (archicad, revit-modeling), earthworks volumes (earthworks) or IFC checks after export (model-health-check, ids-validation)."
license: MIT
compatibility: "Needs Vectorworks Architect or Landmark."
---

# Vectorworks (Architect and Landmark)

Current release: Vectorworks 2027 (English edition September 2026); the IFC versions below
were checked in the 2027 help (last verified: 2026-12-19), other facts in the 2026 help
(last verified: 2026-12-17). Tool names and IFC mapping options
change between versions.

## Template and structure

* Start from the office **template**: classes, layers, stories, text and dimension
  styles, data tags, records and the Data Manager mapping come from it.
* **Design layers** hold the model (one per storey part, such as floor, ceiling,
  roof). **Sheet layers** hold drawings with viewports. Never draw the model on sheet
  layers.
* **Stories and layer levels:** define stories with their elevations; design layers
  attach to them, and walls bind to levels (top and bottom), so storey changes update
  the model.
* **Classes** describe what an object is (walls-exterior, furniture, planting) and drive
  visibility and graphics. Layers say *where*, classes say *what*.
* Set the units and **document georeferencing** before importing survey or GIS data
  (`shared-coordinates`).

## BIM objects

| Object | Rule |
|---|---|
| Walls | Wall styles with components (core, finishes); set bound heights to levels |
| Slabs, roofs | Slab and roof styles with components; join to walls |
| Doors, windows | Plug-in objects inserted in walls; use styles, not free settings |
| Curtain walls | Curtain wall tool with frame and panel styles |
| Stairs, railings | Dedicated tools |
| Spaces | Space objects for areas, room data and schedules |
| Furniture, equipment | **Symbols** (edit one, all update); set the IFC entity |

* Model with styles: by-style parameters keep the model consistent and edit globally.
* Avoid generic solids for building elements; if unavoidable, attach IFC data.

## Data and documentation

* **Records** attach custom data; **data tags** in viewports read object data, so
  annotation stays live.
* **Worksheets** with database rows (criteria by class, layer, object type) build
  schedules; editing a cell can change the model.
* Use viewport class and layer overrides for drawing graphics, not edits to the model.

## IFC mapping and export

1. In the **Data Manager** (*Tools > Data Manager*), map Vectorworks objects and records to IFC entities and
   property sets; map classes to IFC types where the office standard says so.
2. Check IFC data on selected objects in the Object Info palette.
3. Export with *File > Export > Export IFC Project* (IFC2x3, IFC4 or IFC4x3 in
   Vectorworks 2026 and 2027, as agreed) with the right stories, georeference and model view;
   export only the layers and classes needed. Assigning layers to IFC storeys needs
   Architect or Landmark.
4. Before sharing, check the file with `model-health-check` and, when the project has an IDS, `ids-validation` (coordination plugin).

## Site and landscape (Landmark)

* Build the **site model** from survey data (3D polygons, stake objects, contours);
  keep the existing model locked and show proposed versus existing.
* Use **site modifiers** (pads, grade limits, texture beds) for design grading, then
  update the site model; check cut and fill.
* **Hardscapes**, **landscape areas** and **plant** objects carry data (species,
  quantities, sizes) for schedules and IFC.
* Keep the site and building in the same georeferenced coordinate system.

## Collaboration and automation

* **Project Sharing** for multi-user work: one shared project file, a local working
  file per user. Host it on a shared drive, Vectorworks Cloud or a Project Sharing
  Server; everyone runs the same Vectorworks version. Check out by layer or object only
  what you edit, and commit often; checked-out items stay editable offline.
* Automate with **Marionette** (visual scripting) or **Python** scripts for repeated
  tasks; keep scripts in the office library.

## Units

* Set units in *File > Document Settings > Units*; choose the source unit explicitly when
  importing DWG/DXF and measure a known dimension.
* General unit checks: `cad-interop`.

## Pitfalls

* **Model on sheet layers:** it is missing from worksheets and IFC; model on design layers.
* **Layers for what an object is:** classes say what, layers say where; mixing them breaks
  visibility and IFC mapping.
* **Unmapped objects and records** export without the intended IFC entity or property
  sets; check the Object Info palette before export.
* **Worksheet edits:** editing a database row cell changes the model.
* **Georeference after import:** survey or GIS data imported before document
  georeferencing lands at the wrong place.

## Limits

* Project Sharing needs one Vectorworks version for the whole team and is not supported
  on virtual machines (Vectorworks help).
* Objects drawn as generic solids carry no IFC meaning until mapped in the Data Manager.
* Worksheet database rows write back to the model: a worksheet is not a safe read-only
  report.
* IFC storey mapping and Landmark site tools depend on the product (Architect, Landmark).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
