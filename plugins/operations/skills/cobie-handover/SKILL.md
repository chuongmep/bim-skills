---
name: cobie-handover
description: "Prepares COBie (Construction Operations Building information exchange) asset data for handover to facilities management - extracting COBie 2.4 Contact, Facility, Floor, Space, Zone, Type, Component, System and Attribute worksheets from IFC into Excel or CSV, finding missing values, duplicate names and unreadable durations, and mapping IFC property sets to COBie fields. Use when the user mentions COBie, FM handover in COBie format, O&M data, or AIM (asset information model) population as COBie. Not for an asset register in the client's own format or the definition of which assets are maintainable (see fm-asset-data), nor for a space inventory with area checks (see space-management)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# COBie handover

COBie is a spreadsheet-shaped subset of the model that FM systems import. In ISO 19650
terms it is part of the **asset information model (AIM)** delivered against the AIR.
Most failed handovers have the same cause: the geometry is fine but the manufacturer,
serial number and space data were never captured.

## Extract and review

```bash
uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --created-by fm@client.com
uv run scripts/cobie_extract.py model.ifc -o cobie_csv/ --format csv
uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --component-classes IfcFlowTerminal IfcEnergyConversionDevice IfcDoor
```

The workbook has the COBie 2.4 sheets Contact, Facility, Floor, Space, Zone, Type,
Component, System and Attribute (columns in NBIMS-US V3 order; Attribute lists the
single-value properties of floors, spaces, types and components) plus a `Gaps` sheet:
empty required values (including space areas and AssetType), duplicate names per sheet,
guarantors that are not e-mails and durations that could not be read. **Not produced:**
Document, Spare, Resource, Job, Impact, Assembly, Connection, Coordinate and Issue; most
clients require at least Document, so add it in the FM platform or by hand. Areas and
heights come from any quantity set (Qto_* first, then IFC2X3 `BaseQuantities`). AssetType
is never defaulted: furniture types are Movable, other types without
`COBie_Asset.AssetType` are listed as gaps. Exit code 1 means there are gaps, 2 that the IFC could not be read.
It is a **review tool, not a certified export**: final COBie must pass the client's
checker (for example the COBie QC reporter or the platform the client uses). Fill the
Contact sheet (company, phone) and the Type columns from `Shape` onwards by hand or in the
FM platform; IFC rarely carries them.

Which elements become components: the maintainable assets defined in `fm-asset-data`
(§3 there), plus `IfcDoor`, `IfcWindow` and `IfcFurnishingElement`. Pipe, duct and cable
segments, fittings and ports (`IfcFlowSegment`, `IfcFlowFitting`, `IfcDistributionPort`)
are never components, even if you pass a parent class. Ask the client's AIR for the exact
list and pass it with `--component-classes`.

## Where each field comes from

| COBie field | IFC source (first non-empty wins) |
|---|---|
| Space.FloorName | storey that aggregates the space |
| Space/Type Category | classification reference (Uniclass, OmniClass) on the element, else its type |
| Type.Manufacturer | `Pset_ManufacturerTypeInformation.Manufacturer` |
| Type.ModelNumber | `Pset_ManufacturerTypeInformation.ModelLabel`, then `.ModelReference` |
| Type.ExpectedLife | `Pset_ServiceLife.ServiceLifeDuration` (ISO 8601 `P15Y` → 15, in years) |
| Type.WarrantyGuarantorParts | `COBie_Warranty.WarrantyGuarantorParts`, then `Pset_Warranty.PointOfContact` (an e-mail that is on the Contact sheet) |
| Type.WarrantyDurationParts | `COBie_Warranty.WarrantyDurationParts`, then `Pset_Warranty.WarrantyPeriod` (`P2Y6M` → 2.5 years) |
| Type.WarrantyGuarantorLabor, DurationLabor | `COBie_Warranty.*` only (IFC has one warranty set) |
| Type.WarrantyDescription | `COBie_Warranty.WarrantyDescription`, then `Pset_Warranty.WarrantyContent` |
| Component.Space | spaces that contain or reference the component, comma separated |
| Zone.SpaceNames, System.ComponentNames | members of each `IfcZone` and `IfcSystem` |
| Component.SerialNumber, BarCode | `Pset_ManufacturerOccurrence.SerialNumber`, `.BarCode` |
| Component.TagNumber | `Tag` attribute |
| ExtIdentifier | `GlobalId` (must stay stable until handover) |

## Fixing gaps

1. **Components with no Space**: the authoring model contains equipment in storeys, not
   rooms. Keep the storey containment and add a space reference in IFC with
   `ifcopenshell.api.spatial.reference_structure(model, products=[...], relating_structure=space)`
   (`assign_container` would move the element out of its storey). In Revit, when you
   export a 3D view with "Export only elements visible in view", tick "Export rooms in 3D
   views" or no `IfcSpace` is written. That option exports the rooms; whether equipment is
   then related to them depends on the exporter version (unverified), so run the script
   and add the references for the gaps.
2. **No Category**: classify types with Uniclass `Pr_` codes (see the
   `uniclass-omniclass` skill in the management plugin).
3. **Durations**: write `Pset_Warranty.WarrantyPeriod` and
   `Pset_ServiceLife.ServiceLifeDuration` as ISO 8601 durations (`P5Y`), not "5 years".
4. **No manufacturer/serial**: these arrive late from the contractor. Agree a template
   (the `Type` and `Component` sheets of this output work) and merge it back with
   `ifc_bulk_edit.py` or in the authoring tool, not by editing the spreadsheet only. The
   model and COBie must agree.

## Rules

* COBie dates are ISO 8601; `CreatedBy` and every guarantor must be an e-mail that
  appears on the Contact sheet. The script lists them there; complete company and phone.
* Names must be unique within a sheet. Duplicate type names are the most common
  rejection reason; the `Gaps` sheet lists them.
* Use "n/a" only where the client's COBie responsibility matrix allows it. Never fill
  blanks with placeholders just to pass a checker.
* For UK projects, follow the client's AIR and BS EN ISO 19650-3 for the operational
  phase. COBie 2.4 is the version in use; check whether the client requires the US NBIMS
  or UK variant.
