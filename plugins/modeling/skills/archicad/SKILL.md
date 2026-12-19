---
name: archicad
description: "Models, documents and exports projects in Graphisoft Archicad. Use when the user sets up an Archicad template or attributes (layer combinations, building materials, intersection priority), works with Teamwork, renovation filters or Design Options, writes a GDL object, scripts Archicad through the JSON API or Tapir, or exports IFC with translators and georeferencing. Not for Revit (revit-modeling), Vectorworks (vectorworks) or IFC checks after export (model-health-check, ids-validation)."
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
  release everything before you leave. Reservations cover elements and attributes
  (layers, pens, building materials...) separately; a held attribute blocks more people
  than a held element, so release attributes first.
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
   IfcTunnel (Archicad 30, October 2026, reads more IFC 4.3 entities on import; check its
   export before relying on it); for building coordination keep IFC4 Reference View
   unless the receiver needs 4.3 (last verified: 2026-12-17).
2. Map classifications to IFC entities (*Type Mapping for Export*) and properties to
   property sets (*Property Mapping for Export*; custom IFC properties in *IFC Scheme
   Setup*). Archicad 30 can also map a classification (on Zones or Morphs, for example) to
   `IfcSpatialZone` in IFC4 and IFC4x3 export. Details: `ifc`, references/export-mapping.md.
3. Georeferencing: set the survey point and export it as `IfcMapConversion` from the
   translator (Archicad 26 and later; `shared-coordinates`). **Archicad 29 IFC 4.3
   export drops `IfcMapConversion` and `IfcProjectedCRS`** (reproduced by Graphisoft staff
   on the community forum, logged as a bug for a hotfix). No fix is listed in the 29.2.1
   notes or the Archicad 30 *IFC Improvements* page, so treat it as open (last verified:
   2026-12-19). Export IFC4 for georeferenced exchange, or
   check every 4.3 file with `georef_check.py` (`gis-bim`).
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
* For larger scripts use `multiconn_archicad`, a community-maintained typed
  client (not from Graphisoft; Python 3.12-3.14) for both Tapir and official commands.
* Read before you write: run commands that delete or change with `"dryRun": true` first,
  check `wouldDelete` / `wouldChange`, then run for real on a copy of the project.
* AI assistants: the Tapir MCP server lets an agent call the commands directly; the
  command list for writing scripts is at `https://archicad-api.com/commands.md`.

## Units

* Set working units in *Options > Project Preferences > Working Units*, and check the units
  set in the IFC translator, which can differ from the project.
* General unit checks: `cad-interop`.

## Pitfalls

* **Unclassified elements** (Morph and objects most often) export as
  `IfcBuildingElementProxy` whatever they look like; classify before export.
* **One translator for everything:** the default translator is not set up for coordination
  or handover; keep one translator per purpose, with its own units checked.
* **Duplicate layers, pens or materials after a paste:** copied from another project's
  attributes; clean up with the *Attribute Manager*.

## Limits

* IFC 4.3 export (29+) uses IFC4 type mapping: no `IfcBridge`, `IfcTunnel` or other
  infrastructure entities; and the Archicad 29 georeferencing bug above.
* Graphisoft's own JSON API covers mostly queries and a limited set of changes; Tapir
  adds many write commands. Not every element type can be created through either
  (unverified per version: check the command list).
* The JSON API needs a running Archicad with the project open; there is no headless mode.
* Teamwork needs BIMcloud (or BIMcloud Basic); a project file on a shared drive is not
  Teamwork.
* **API writes without a dry run:** Tapir commands that delete or change act at once; run
  them with `"dryRun": true` first, on a copy.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
