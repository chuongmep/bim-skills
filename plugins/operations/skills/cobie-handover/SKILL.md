---
name: cobie-handover
description: Prepares COBie (Construction Operations Building information exchange) asset data for handover to facilities management - extracting Facility, Floor, Space, Type and Component worksheets from IFC into Excel or CSV, finding missing required values, and mapping IFC property sets to COBie fields. Use when the user mentions COBie, FM handover in COBie format, O&M data, or AIM (asset information model) population as COBie. Not for an asset register in the client's own format (fm-asset-data).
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

The workbook has the five core COBie 2.4 sheets plus a `Gaps` sheet listing every empty
required value. It is a **review tool, not a certified export**: final COBie must pass
the client's checker (for example the COBie QC reporter or the platform the client uses).

Which elements become components: by default every `IfcDistributionElement` (MEP
equipment, terminals, fittings), `IfcDoor`, `IfcWindow`, `IfcFurnishingElement` and
`IfcTransportElement`. Walls, slabs and structure are not maintainable assets. Ask the
client's AIR for the exact list and pass it with `--component-classes`.

## Where each field comes from

| COBie field | IFC source (first non-empty wins) |
|---|---|
| Space.FloorName | storey that aggregates the space |
| Space/Type Category | classification reference (Uniclass, OmniClass) on the element, else its type |
| Type.Manufacturer | `Pset_ManufacturerTypeInformation.Manufacturer` |
| Type.ModelNumber | `Pset_ManufacturerTypeInformation.ModelLabel`, then `.ModelReference` |
| Type.ExpectedLife | `Pset_ServiceLife.ServiceLifeDuration` |
| Type.Warranty* | `Pset_Warranty.*` |
| Component.Space | the `IfcSpace` that contains the component |
| Component.SerialNumber, BarCode | `Pset_ManufacturerOccurrence.SerialNumber`, `.BarCode` |
| Component.TagNumber | `Tag` attribute |
| ExtIdentifier | `GlobalId` (must stay stable until handover) |

## Fixing gaps

1. **Components with no Space**: the authoring model contains equipment in storeys, not
   rooms. In Revit, export with "Export rooms in 3D view"/space boundaries and enable the
   COBie setup of the IFC exporter; or assign spaces in IFC with
   `ifcopenshell.api.spatial.assign_container` (see `ifc` in the data plugin).
2. **No Category**: classify types with Uniclass `Pr_` codes (see the planning
   `uniclass-omniclass` skill in the management plugin).
3. **No manufacturer/serial**: these arrive late from the contractor. Agree a template
   (the `Type` and `Component` sheets of this output work) and merge it back with
   `ifc_bulk_edit.py` or in the authoring tool, not by editing the spreadsheet only. The
   model and COBie must agree.

## Rules

* COBie dates are ISO 8601; `CreatedBy` must be an e-mail that also appears on the
  Contact sheet (add the Contact sheet manually or in the FM platform).
* Names must be unique within a sheet. Duplicate type names are the most common
  rejection reason.
* Use "n/a" only where the client's COBie responsibility matrix allows it. Never fill
  blanks with placeholders just to pass a checker.
* For UK projects, follow the client's AIR and BS EN ISO 19650-3 for the operational
  phase. COBie 2.4 is the version in use; check whether the client requires the US NBIMS
  or UK variant.
