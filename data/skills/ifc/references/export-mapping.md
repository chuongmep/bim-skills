# IFC export mapping

Bad IFC is almost always a configuration problem in the authoring tool. Fix the export
setup once, save it as a project template, and every later export is right.

## Diagnose first

Run the summary ([query.md](query.md)) on the exported file and look for:

| Symptom | Likely cause |
|---|---|
| Many `IfcBuildingElementProxy` | category or family not mapped to an IFC class |
| Psets named "Dimensions", "Identity Data", "Other" | "Export Revit property sets" on, no mapping file. Revit 2027 with IFC exporter 27.4 or later writes extended properties to a set named after the element that contains them, no longer to "Other": update IDS rules, mappings and queries that look for "Other" ([release 27.4.0.30](https://github.com/Autodesk/revit-ifc/releases/tag/IFC_v27.4.0.30), last verified: 2026-12-19) |
| No `Pset_*Common` | "Export IFC common property sets" off |
| No `Qto_*` | "Export base quantities" off |
| Elements in the wrong storey | Revit: level not marked *Building Story*; Archicad: home story |
| Model kilometres away or rotated | shared coordinates / survey point and the georeferencing settings |
| GlobalIds change between exports | Revit derives the GUID from the element's UniqueId, so changes usually come from: elements deleted and redrawn (or copied in from another model), *Split walls, columns, ducts by level* (each part gets a new GUID), a different exporter version or settings between issues, and parts/assemblies being rebuilt (unverified per exporter version). "Store the IFC GUID in an element parameter after export" helps trace GUIDs. Test with one element you know did not change |
| Huge file | export of linked files, detailed MEP fittings, or Design Transfer View when Reference View was enough |

## Revit (Autodesk IFC exporter, Revit 2024-2027)

1. **File > Export > IFC > Modify setup**. Start from `IFC4 Reference View` for coordination
   and handover, `IFC4 Design Transfer View` only when the recipient must edit geometry,
   `IFC 2x3 Coordination View 2.0` only when required.
2. **Property Sets tab**: enable *Export IFC common property sets* and *Export base
   quantities*. Turn *Export Revit property sets* off for deliverables unless the EIR
   wants them. Map parameters to property sets:
   * **Revit 2026.3 and later**: use the *Property Mapping* drop-down in *Modify Setup*; the "..."
     button creates, edits, imports and exports mapping configurations (built-in sets or
     your own user-defined sets) without editing a text file. Export the configuration with
     the setup so the team shares it.
     ([What's New in Revit 2027](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-WhatsNew/files/GUID-C057D715-1571-4D11-8F02-417F3B385577.htm), last verified: 2026-12)
   * **Revit 2024 to 2026.2** (and later releases when the team keeps text files; the
     mapping configurations import and export as text files): enable *Export user defined property sets* and point it to a
     mapping file (template: [assets/revit-user-defined-psets.txt](../assets/revit-user-defined-psets.txt)).
3. **Category mapping**: *File > Export > Options > IFC Options* (Export category
   mapping in recent versions). Map every category used in the model; save the mapping
   with the template.
4. **Per-element overrides**. Revit 2023 and later have built-in parameters: *Export to
   IFC As* and *IFC Predefined Type* on the instance, *Export Type to IFC As* and *Type IFC
   Predefined Type* on the type. Values such as `IfcFurniture`, `IfcSlab` with predefined
   type `ROOF`, or *Don't Export*. The older shared parameters `IfcExportAs` /
   `IfcExportType` are legacy; which of them each exporter version still reads is
   unverified, so do not mix both on one element.
   * `IfcName`, `IfcDescription`, `IfcObjectType`, `IfcTag`, `IfcLongName` override attributes.
5. **General tab**: *Coordinate Base* = *Shared Coordinates* for coordination models (the
   project base point puts linked models in different places), phase to export, space
   boundaries (1st level for energy analysis), *Split walls, columns, ducts by level* if the EIR requires per-storey elements.
6. **Advanced tab**: *Store the IFC GUID in an element parameter after export* (keeps
   GlobalIds stable), *Export bounding box* off, *Include IFCSITE elevation* per BEP.
7. **Geographic Reference** (recent exporter versions): set the EPSG code of the project
   CRS so an IFC4 file gets `IfcMapConversion` and `IfcProjectedCRS`. Check the result
   with `georef_check.py` in `gis-bim`.
8. Set *Building Story* only on real storey levels (Level properties). Reference levels
   should not become `IfcBuildingStorey`.
9. Save the setup with a project-specific name and export it as JSON so the whole team uses it.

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

## Tekla Structures (2024-2026)

* *File > Export > IFC*: Tekla 2026 has one *Export IFC* dialog; pick the version first
  (IFC2x3, IFC4 or IFC4.3, which follows IFC 4.3.2 and covers the Building and Bridge
  domains), and the dialog shows the settings for that version. Tekla 2024-2025 have
  separate IFC2x3 and IFC4 dialogs. Choose *Reference View* for coordination (IFC2x3
  CV2.0 only when required), export type *Surface geometry* for coordination, *Steel
  fabrication* view for fabricators. Tekla 2026 also exports `IfcCovering`,
  `IfcCurtainWall`, `IfcRampFlight` and `IfcStairFlight`
  ([Tekla 2026 IFC changes](https://help.trimble.com/doc/tekla-structures/2026/rel_int_enhanced_ifc_interoperability), last verified: 2026-12).
* Entity mapping per part: *Part properties > IFC export* (IFC entity and predefined
  type), so a plate does not become `IfcBuildingElementProxy`.
* Properties: *Advanced > Property sets* uses property set definitions in
  `IfcPropertySetConfigurations*.xml` (edit via *Additional property sets* in the export
  dialog). Map Tekla UDAs and template attributes to `Pset_*` names.
* Use *Location by* (model origin / work plane / base point) consistently with the
  architecture model's shared coordinates.

## Verify the template

Export a small test model, then: summary ([query.md](query.md)), IDS check against the project
requirements (`ids-validation`), and open in an independent viewer. Record the exporter
version: behaviour changes between releases.

The menu paths above are for current releases. If a user's version differs, ask for a
screenshot of their dialog instead of guessing.
