---
name: archicad
description: "Models and documents in Graphisoft Archicad to a BIM standard - template and attributes (layers and layer combinations, building materials with intersection priority, composites, complex profiles, pens and line types), stories and reference lines, Teamwork, renovation filters, graphic overrides and model view options, classifications and properties, GDL objects, and IFC export with translators. Use when the user models, documents or sets up a project in Archicad, writes or fixes a GDL object, or exports Archicad models to IFC for coordination. Not for Revit (revit-modeling) or IFC checks after export (model-health-check, ids-validation)."
license: MIT
compatibility: "Needs Graphisoft Archicad."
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
* **Design Options (Archicad 27+):** keep open alternatives in design option sets and
  show them per view through the *Design Option Combination*, not as hotlinks, layers or
  copies of the model. Before the final IFC or handover, keep the chosen option in the
  main model and remove the others, unless the BEP asks for options.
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

1. Use an **IFC translator** made for the purpose. For IFC4, pick *Reference View* for
   coordination and handover, *Design Transfer View* only when the receiver must edit
   geometry. Do not use the default for everything. IFC4.3 export (Archicad 29+) is
   schema-valid but still uses IFC4 type mapping and cannot write IfcBridge or
   IfcTunnel; for building coordination keep IFC4 Reference View unless the receiver
   needs 4.3 (last verified: 2026-12).
2. Map classifications to IFC entities (*Type Mapping for Export*) and properties to
   property sets (*Property Mapping for Export*; custom IFC properties in *IFC Scheme
   Setup*). Details: `ifc`, references/export-mapping.md.
3. Georeferencing: set the survey point and export it as `IfcMapConversion` from the
   translator (Archicad 26 and later; `shared-coordinates`).
4. Export only the elements needed (layer combination or filter), and check the file
   with `model-health-check` and, when the project has an IDS,
   `ids-validation` (coordination plugin) before you share it.

## Automation (JSON / Python API)

* Use **Tapir** (free add-on, Archicad 25 and later): it adds hundreds of commands to
  Archicad's JSON API for elements, properties, classifications, attributes, views,
  layouts and issues.
  Install it with the Tapir Installer, or from the Rhino Package Manager (`tapir`) for
  Grasshopper.
* Archicad answers JSON on `http://127.0.0.1:19723` (more instances: 19724, 19725, ...)
  with a project open. Tapir commands go through `API.ExecuteAddOnCommand` with
  `commandNamespace: "TapirCommand"`; the standard library (`urllib.request`) is enough:

  ```python
  import json, urllib.request

  def archicad(command, parameters=None, port=19723):
      body = json.dumps({"command": command, "parameters": parameters or {}}).encode()
      request = urllib.request.Request(f"http://127.0.0.1:{port}", body,
                                       {"Content-Type": "application/json"})
      with urllib.request.urlopen(request, timeout=30) as response:
          return json.load(response)

  print(archicad("API.IsAlive"))                       # {"succeeded": true, "result": {...}}
  walls = archicad("API.GetElementsByType", {"elementType": "Wall"})
  print(len(walls["result"]["elements"]), "walls")
  ```

  Written against the documented JSON API, not run against a live Archicad here.
* For larger scripts use `multiconn_archicad` (Python 3.12+), the official typed client
  for both Tapir and official commands.
* Read before you write: run commands that delete or change with `"dryRun": true` first,
  check `wouldDelete` / `wouldChange`, then run for real on a copy of the project.
* AI assistants: the Tapir MCP server lets an agent call the commands directly; the
  command list for writing scripts is at `https://archicad-api.com/commands.md`.

## Units

* Set working units in *Options > Project Preferences > Working Units*, and check the units
  set in the IFC translator, which can differ from the project.
* General unit checks: `cad-interop`.

## Pitfalls

* **Attributes from another project:** copying elements or mixing templates brings
  duplicate layers, pens and building materials; transfer them with the *Attribute Manager*.
* **Unclassified elements** (Morph and objects most often) export as
  `IfcBuildingElementProxy` whatever they look like; classify before export.
* **One translator for everything:** the default translator is not set up for coordination
  or handover; keep one translator per purpose, with its own units checked.
* **Design options left in** at the final IFC duplicate elements in quantities and clash
  runs; keep the chosen option in the main model and remove the rest.
* **API writes without a dry run:** Tapir commands that delete or change act at once; run
  them with `"dryRun": true` first, on a copy.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
