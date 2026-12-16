---
name: archicad
description: Models and documents in Graphisoft Archicad to a BIM standard - template and attributes (layers and layer combinations, building materials with intersection priority, composites, complex profiles, pens and line types), stories and reference lines, Teamwork, renovation filters, graphic overrides and model view options, classifications and properties, GDL objects, and IFC export with translators. Use when the user models, documents or sets up a project in Archicad, writes or fixes a GDL object, or exports Archicad models to IFC for coordination. Not for Revit (revit-modeling) or IFC checks after export (data and coordination plugins).
---

# Archicad

## Template and attributes

* Start every project from the office template. Attributes are project data, and
  mixing templates causes duplicate layers, pens and materials. Use the *Attribute
  Manager* to transfer attributes between projects.
* **Layers and layer combinations:** use one layer per element group, and one layer
  combination per drawing type. Visibility is controlled by combinations, not by
  hiding elements.
* **Building materials:** each one has an **intersection priority**. Walls, slabs and
  columns clean up by priority, so set the priorities so that structure wins over
  finishes.
* Use **composites** (layered walls and slabs) and **complex profiles** for real
  build-ups. Name them like the specification.

## Modelling

* Set up the stories and reference lines (grids) first. Elements belong to a home story,
  with top links to the story above where possible.
* Use the right tool for each element (Wall, Slab, Column, Beam, Roof, Shell,
  Curtain Wall, Stair, Railing). Morph and objects are only for what the tools cannot
  model, and they must be classified.
* **Teamwork (BIMcloud):** reserve only what you edit, send and receive often, and
  release everything before you leave.
* **Renovation:** set the status (Existing, To be demolished, New) and use renovation
  filters per view, not separate models.
* Use **Graphic overrides** and **Model View Options** for the presentation; do not
  change the attributes for one drawing.

## Data

* **Classification:** use the project system (Archicad, Uniclass, OmniClass). Every
  element gets a class, because IFC export and schedules depend on it.
* **Properties:** use properties defined in the template (with expressions where they
  are calculated), mapped to IFC property sets in the translator.
* Interactive schedules for checking. Values edited in the schedule change the model.

## GDL objects

* Parameters have clear names and types. Put the 2D symbol in the 2D script and the
  model in the 3D script, with resolution parameters for curves.
* Keep objects light: hotspots for editing, as few primitives as possible, no imported
  heavy meshes.
* Test in plan, section and 3D, at several sizes, and in IFC export.

## IFC export

1. Use an **IFC translator** made for the purpose (coordination view, reference view,
   handover). Do not use the default for everything.
2. Map classifications to IFC entities and properties to property sets, and include
   the georeferencing (`shared-coordinates`).
3. Export only the elements needed (layer combination or filter), and check the file
   with the data and coordination plugins before you share it.

## Units

* Set working units in *Options > Project Preferences > Working Units*, and check the units
  set in the IFC translator, which can differ from the project.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
