---
name: ifc
description: "Everything IFC (Industry Foundation Classes, ISO 16739) with IfcOpenShell - how models are structured (schemas IFC2X3/IFC4/IFC4X3, entities, spatial structure, types, Pset and Qto sets, relationships, placements, units, GlobalIds), summarising and querying models into tables and CSV, bulk-editing properties and attributes on a copy, creating models from a JSON spec or Python, fixing IFC exports from Revit, Archicad and Tekla, and faster engines and MCP servers (ifcnext, IFClite). Use when the user asks how IFC represents something, opens, inspects, counts, schedules, edits, creates or repairs an IFC file, or fixes missing data after export. Not for IDS files (ids-authoring), BCF issues (bcf-workflow) or rule-based model checks (coordination plugin)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IFC

One skill for IFC (ISO 16739). The concepts below answer "how does IFC represent X?";
open the reference for hands-on work.

| Task | Read | Script |
|---|---|---|
| Summarise a model, select and tabulate elements, recipes, faster engines (ifcnext, IFClite) | [references/query.md](references/query.md) | `ifc_summary.py`, `ifc_query.py` |
| Bulk-edit properties and attributes, move to storeys, classify, fix proxies | [references/edit.md](references/edit.md) | `ifc_bulk_edit.py` |
| Create a model from a JSON spec or in Python | [references/create.md](references/create.md) | `ifc_from_spec.py` |
| Fix exports from Revit, Archicad, Tekla (classes, Psets, units) | [references/export-mapping.md](references/export-mapping.md) | – |
| Which class or Pset to use | [references/entity-cheatsheet.md](references/entity-cheatsheet.md), [references/common-psets.md](references/common-psets.md) | – |

Quick start: `uv run scripts/ifc_summary.py model.ifc`, then
`uv run scripts/ifc_query.py model.ifc "IfcWall" -c Name -c Pset_WallCommon.FireRating`.
Edits always go to a copy first and are verified with a new summary.

## The five ideas that explain most IFC questions

1. **Everything is an entity with a class.** `IfcWall`, `IfcDoor`, `IfcSpace`. The class
   says *what it is*. `PredefinedType` refines it (`IfcSlab.PredefinedType = ROOF`). If
   nothing fits, use `USERDEFINED` + `ObjectType`. Do not fall back to
   `IfcBuildingElementProxy` unless the element is genuinely unclassifiable.
2. **Relationships are objects.** Nothing points directly to its container or properties;
   `IfcRel*` entities link them. Know these eight:

   | Relationship | Links | Read with (`ifcopenshell.util.element`) |
   |---|---|---|
   | `IfcRelAggregates` | whole and parts (project, site, building, storey, space; assemblies) | `get_aggregate`, `get_parts` |
   | `IfcRelContainedInSpatialStructure` | element and the storey/space it is on | `get_container` |
   | `IfcRelDefinesByType` | occurrence and its type (`IfcWallType`) | `get_type` |
   | `IfcRelDefinesByProperties` | object and a Pset/Qto | `get_psets` |
   | `IfcRelAssociatesMaterial` | object/type and material, layer set or profile set | `get_material` |
   | `IfcRelAssociatesClassification` | object and a classification code (Uniclass, OmniClass) | `ifcopenshell.util.classification.get_references` |
   | `IfcRelVoidsElement` / `IfcRelFillsElement` | wall and opening, opening and door/window | `get_openings` (openings in a wall), `get_voided_element` (wall of an opening), `get_filled_void` (opening of a door/window) |
   | `IfcRelAssignsToGroup` | element and a system/zone/group | `get_groups` |

3. **Spatial structure is a strict tree.** `IfcProject > IfcSite > IfcBuilding >
   IfcBuildingStorey > IfcSpace` (aggregation). Physical elements are *contained* in
   exactly one spatial element, normally the storey. They are not aggregated into it.
   An element with no container is an "orphan" and a QA defect.
4. **Types carry shared data.** Properties on the type apply to every occurrence;
   occurrence values override type values with the same Pset and name. Always check both
   (`get_psets(element)` already merges them, `should_inherit=False` gives occurrence only).
5. **Geometry is separate from meaning.** `Representation` (Body, Axis, FootPrint, Box)
   and `ObjectPlacement` (relative to the container) hold geometry. Units come from
   `IfcProject.UnitsInContext`: a "3000" may be millimetres. Convert with
   `ifcopenshell.util.unit.calculate_unit_scale(model)` (multiply to get metres).

## Choosing a schema

| Schema | Use it when |
|---|---|
| IFC2X3 TC1 | A recipient's tool or contract only accepts it (still common for COBie 2.4 and older checkers) |
| IFC4 ADD2 TC1 | Default for buildings: better types, materials, quantities, IDS support |
| IFC4X3 ADD2 | Infrastructure (roads, rail, bridges, ports) and alignment; ISO 16739-1:2024 |

IFC2X3 differences that break scripts: `IfcDoorStyle`/`IfcWindowStyle` instead of
`IfcDoorType`/`IfcWindowType`, no `IfcMapConversion` (georeferencing via
`IfcSite.RefLatitude` or property sets), and `PredefinedType` is missing on many classes.

## Property sets and quantities

* `Pset_*` and `Qto_*` names are **reserved for buildingSMART standard sets**. Company
  data goes in a project prefix (`ACME_Common`) or `CPset_` (`CPset_Project`); this is the
  one rule other skills point to. Never invent a `Pset_` name.
* Look up the standard property for a requirement before creating a custom one. Common
  ones are listed in [references/common-psets.md](references/common-psets.md).
* Quantities live in `IfcElementQuantity` (`Qto_WallBaseQuantities.NetVolume`).

## GlobalId rules

`GlobalId` is a 22-character base64-compressed GUID. It must be unique in the file and
**stable across re-exports**: issue tracking (BCF), COBie and clash history depend on it.
Revit derives it from the element's UniqueId, so it survives re-exports of the same
element; deleting and re-creating an element gives it a new one (more causes in
[references/export-mapping.md](references/export-mapping.md)).

## Answering "why is my data missing?"

Check in this order: (1) was the property exported (Revit: property set mapping file,
"export Revit property sets", "export base quantities"); (2) is it on the type rather
than the occurrence; (3) is the element the class you expect, or a proxy; (4) is the
exported model view (Coordination View 2.0, Reference View, Design Transfer View)
stripping it.

## Units

* Lengths, areas, volumes and masses each have their own unit (`LENGTHUNIT`, `AREAUNIT`,
  `VOLUMEUNIT`, `MASSUNIT`); never square or cube the length factor. Convert each quantity
  with `unit_to_si` (copy it from `scripts/ifc_query.py`), which raises the SI prefix to
  the unit's power (MILLI SQUARE_METRE = 1e-6 m2) and returns mass in kg.
  `calculate_unit_scale(model, unit_type)` is right only for length and angle: for
  prefixed areas, volumes and masses it gives wrong factors (0.001 for mm2).
* Check `PLANEANGLEUNIT` (degrees or radians).
* IFC2X3 exports from imperial projects often use conversion-based units (feet, inches);
  always read units instead of assuming mm or m.
* Quantity sets can come from different tools with different units in a federated set;
  normalise to SI before summing (`ifc_query.py --si`).

## Pitfalls

* Select `IfcWall`, never `IfcWallStandardCase`: it is deprecated in IFC4 and removed in
  IFC4X3, and `IfcWall` already includes subclasses.
* Empty `Qto_*` sums: many exporters omit quantities unless "export base quantities" is
  on. Check that the sets exist before reporting a total.
* Avoid the `ePset_`/`EPset_` prefix for custom sets: Revit's exporter uses it for its own.
* `ObjectPlacement` is relative to the container's placement. Get world coordinates with
  `ifcopenshell.util.placement.get_local_placement`, then scale from the file's length unit.
* Site latitude/longitude alone is approximate, not georeferencing; IFC4 and later need
  `IfcMapConversion` to an `IfcProjectedCRS`.

## References

* [references/entity-cheatsheet.md](references/entity-cheatsheet.md): which class to use
  for common building elements, with predefined types.
* [references/common-psets.md](references/common-psets.md): the standard properties most
  often required in EIRs.
* [references/ifc-engines.md](references/ifc-engines.md): read when IfcOpenShell is too slow
  or the user mentions ifcnext, IFClite or an IFC MCP server.
* [assets/building-spec.json](assets/building-spec.json): a complete spec for
  `ifc_from_spec.py`; copy and edit it when creating a model.
* [assets/revit-user-defined-psets.txt](assets/revit-user-defined-psets.txt): copy it when a
  Revit export needs custom property sets (user-defined mapping file).
* Official documentation: <https://ifc43-docs.standards.buildingsmart.org/> and
  <https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/>.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
