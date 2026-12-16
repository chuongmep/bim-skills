---
name: ifc-export-mapping
description: Configures IFC export from authoring tools - Revit (IFC exporter setup, category mapping, IfcExportAs/IfcExportType parameters, user-defined property sets file, base quantities, IFC4 Reference View vs Design Transfer View), Archicad (IFC translators, type and property mapping) and Tekla Structures (IFC export settings, entity mapping, property set definitions). Use when exported IFC has proxies, missing properties or quantities, wrong classes, wrong storeys or units, or when setting up export templates for a project.
---

# IFC export mapping

Bad IFC is almost always a configuration problem in the authoring tool. Fix the export
setup once, save it as a project template, and every later export is right.

## Diagnose first

Run the `ifc-query` summary on the exported file and look for:

| Symptom | Likely cause |
|---|---|
| Many `IfcBuildingElementProxy` | category or family not mapped to an IFC class |
| Psets named "Dimensions", "Identity Data", "Other" | "Export Revit property sets" on, no mapping file |
| No `Pset_*Common` | "Export IFC common property sets" off |
| No `Qto_*` | "Export base quantities" off |
| Elements in the wrong storey | Revit: level not marked *Building Story*; Archicad: home story |
| Model kilometres away or rotated | shared coordinates / survey point and the georeferencing settings |
| GlobalIds change every export | "Store the IFC GUID in an element parameter after export" off (Revit) |
| Huge file | export of linked files, detailed MEP fittings, or Design Transfer View when Reference View was enough |

## Revit (Autodesk IFC exporter, Revit 2024-2026)

1. **File > Export > IFC > Modify setup**. Start from `IFC4 Reference View` for coordination
   and handover, `IFC4 Design Transfer View` only when the recipient must edit geometry,
   `IFC 2x3 Coordination View 2.0` only when required.
2. **Property Sets tab**: enable *Export IFC common property sets* and *Export base
   quantities*. Enable *Export user defined property sets* and point it to a mapping file
   (template: [templates/revit-user-defined-psets.txt](templates/revit-user-defined-psets.txt)).
   Turn *Export Revit property sets* off for deliverables unless the EIR wants them.
3. **Category mapping**: *File > Export > Options > IFC Options* (Export category
   mapping in recent versions). Map every category used in the model; save the mapping
   with the template.
4. **Per-element overrides** (shared or project parameters, type or instance):
   * `IfcExportAs` = `IfcFurniture`, `IfcSlab.ROOF` (class.predefined type) or
     `DontExport`.
   * `IfcExportType` = predefined type when `IfcExportAs` has none.
   * `IfcName`, `IfcDescription`, `IfcObjectType`, `IfcTag`, `IfcLongName` override attributes.
5. **General tab**: phase to export, space boundaries (1st level for energy analysis),
   *Split walls, columns, ducts by level* if the EIR requires per-storey elements.
6. **Advanced tab**: *Store the IFC GUID in an element parameter after export* (keeps
   GlobalIds stable), *Export bounding box* off, *Include IFCSITE elevation* per BEP.
7. Set *Building Story* only on real storey levels (Level properties). Reference levels
   should not become `IfcBuildingStorey`.
8. Save the setup with a project-specific name and export it as JSON so the whole team uses it.

Revit user-defined property set file format (tab separated):

```
PropertySet:	<Pset name>	<I|T>	<IfcClass>[,<IfcClass>...]
	<IFC property name>	<data type>	[<Revit parameter name>]
```

`I` = instance, `T` = type. Common data types: `Text`, `Label`, `Identifier`, `Boolean`,
`Integer`, `Real`, `Length`, `Area`, `Volume`, `Count`, `PositiveLength`, `Ratio`,
`ThermalTransmittance`, `Power`, `VolumetricFlowRate`. If the Revit parameter name is
omitted, a parameter with the IFC property name is used.

## Archicad (27-29)

* *File > Interoperability > IFC > IFC Translators*: duplicate a predefined translator
  (*General Translator* / *Coordination View*) and edit it.
* **Type mapping**: *IFC Translator > Type Mapping for Export* maps Archicad
  classifications to IFC classes and predefined types. Classify elements correctly in
  the Classification Manager first; the translator follows the classification.
* **Property mapping**: *Property Mapping for Export* maps Archicad properties to
  `Pset_*` properties with the right IFC data type.
* **Geometry**: *Geometry Conversion* (BREP vs extruded), *Model filter* (which elements,
  zones as `IfcSpace`), *Units*, and *Project origin* for georeferencing.
* IFC Manager (*File > Interoperability > IFC > IFC Manager*) shows what each element will export.

## Tekla Structures (2024-2025)

* *File > Export > IFC*: choose *IFC4 Reference View* (or IFC2x3 CV2.0), export type
  *Surface geometry* for coordination, *Steel fabrication* view for fabricators.
* Entity mapping per part: *Part properties > IFC export* (IFC entity and predefined
  type), so a plate does not become `IfcBuildingElementProxy`.
* Properties: *Advanced > Property sets* uses property set definitions in
  `IfcPropertySetConfigurations*.xml` (edit via *Additional property sets* in the export
  dialog). Map Tekla UDAs and template attributes to `Pset_*` names.
* Use *Location by* (model origin / work plane / base point) consistently with the
  architecture model's shared coordinates.

## Verify the template

Export a small test model, then: summary (`ifc-query`), IDS check against the project
requirements (`ids-validation`), and open in an independent viewer. Record the exporter
version: behaviour changes between releases.

The menu paths above are for current releases. If a user's version differs, ask for a
screenshot of their dialog instead of guessing.
