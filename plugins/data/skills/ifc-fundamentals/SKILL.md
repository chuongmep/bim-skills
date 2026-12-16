---
name: ifc-fundamentals
description: Explains how IFC (Industry Foundation Classes, ISO 16739) models are structured - schemas IFC2X3/IFC4/IFC4X3, entities, spatial structure, types, property sets (Pset_) and quantity sets (Qto_), relationships, placements, units and GlobalIds. Use when the user asks what an IFC entity or relationship means, which class or Pset to use for an element, why data is missing after export, how IFC2X3 differs from IFC4, or needs IFC concepts before querying or editing a model.
---

# IFC fundamentals

Use this skill to answer "how does IFC represent X?" correctly, and as the mental model
behind the other `data` skills. For hands-on work, switch to `ifc-query`, `ifc-edit`
or `ifc-create`.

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
   | `IfcRelVoidsElement` / `IfcRelFillsElement` | wall and opening, opening and door/window | `get_voids` / `get_filled_void` |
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

IFC2X3 differences that break scripts: no `IfcWallStandardCase` merge (both exist),
`IfcDoorStyle`/`IfcWindowStyle` instead of `IfcDoorType`/`IfcWindowType`, no
`IfcMapConversion` (georeferencing via `IfcSite.RefLatitude` or property sets), and
`PredefinedType` is missing on many classes.

## Property sets and quantities

* `Pset_*` and `Qto_*` names are **reserved for buildingSMART standard sets**. Company
  data goes in your own prefix (`ACME_Common`, `EPset_` is used by some tools). Never
  invent a `Pset_` name.
* Look up the standard property for a requirement before creating a custom one. Common
  ones are listed in [references/common-psets.md](references/common-psets.md).
* Quantities live in `IfcElementQuantity` (`Qto_WallBaseQuantities.NetVolume`). Many
  exporters omit them unless "export base quantities" is enabled.

## GlobalId rules

`GlobalId` is a 22-character base64-compressed GUID. It must be unique in the file and
**stable across re-exports**: issue tracking (BCF), COBie and clash history depend on it.
Revit keeps it stable through the `IfcGUID` parameter; deleting and re-creating an
element gives it a new one.

## Answering "why is my data missing?"

Check in this order: (1) was the property exported (Revit: property set mapping file,
"export Revit property sets", "export base quantities"); (2) is it on the type rather
than the occurrence; (3) is the element the class you expect, or a proxy; (4) is the
exported model view (Coordination View 2.0, Reference View, Design Transfer View)
stripping it.

## References

* [references/entity-cheatsheet.md](references/entity-cheatsheet.md): which class to use
  for common building elements, with predefined types.
* [references/common-psets.md](references/common-psets.md): the standard properties most
  often required in EIRs.
* Official documentation: <https://ifc43-docs.standards.buildingsmart.org/> and
  <https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/>.
