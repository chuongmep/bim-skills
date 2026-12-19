---
name: cobie-handover
description: "Prepares and checks COBie (Construction Operations Building information exchange) asset data for handover to facilities management - extracting COBie 2.4 Contact, Facility, Floor, Space, Zone, Type, Component, System and Attribute worksheets from IFC into Excel or CSV with a Gaps list, checking an existing COBie workbook from any tool (Revit COBie extension, Archicad, a contractor) for broken cross-references, duplicate names and attribute keys, dates and placeholders, mapping IFC property sets to COBie fields, and the difference between COBie 2.4 and COBie V3 (NBIMS-US V4). Use when the user mentions COBie, a COBie spreadsheet or checker, FM handover in COBie format, O&M data, or AIM (asset information model) population as COBie. Not for an asset register in the client's own format or the definition of which assets are maintainable (see fm-asset-data), nor for a space inventory with area checks (see space-management)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# COBie handover

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

COBie is the AIM subset an FM system imports. Handovers fail on data, not geometry:
manufacturer, serial number and space links captured too late.

## Which COBie (last verified: 2026-12-17)

* **COBie 2.4** (NBIMS-US V3, 2015) is what most CMMS importers and checkers still read,
  and what `cobie_extract.py` writes.
* **COBie V3** is a module of NBIMS-US V4 (published 2023, per NIBS). It renames Floor to
  Level and Contact to Company, drops personal-data fields, adds tables (SpaceType,
  Event, Package, Risk) and a PartOf field, and approves JSON and IFC beside the
  spreadsheet. Source: [nibs.org/cobie](https://www.nibs.org/cobie).
* UK projects may still name **BS 1192-4:2014** in the AIR. It is withdrawn and superseded
  by BS EN ISO 19650-4:2022 (NBS catalogue). Follow the AIR, and ask which version the
  appointing party's checker reads before the first exchange.

## Extract and review

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_extract.py model.ifc -o cobie.xlsx --created-by fm@client.com
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_extract.py model.ifc -o cobie_csv/ --format csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_extract.py model.ifc -o cobie.xlsx --component-classes IfcFlowTerminal IfcEnergyConversionDevice IfcDoor
```

The workbook has the COBie 2.4 sheets Contact, Facility, Floor, Space, Zone, Type,
Component, System and Attribute (columns in NBIMS-US V3 order) plus a `Gaps` sheet:
empty required values (space areas, AssetType...), duplicate names per sheet, guarantors
that are not e-mails, unreadable durations (and plain numbers read as seconds), broken
references between sheets (Space.FloorName, Component.Space), names with a comma, duplicate
Attribute keys and extra buildings. GFA spaces (gross-area boundaries) are left out and named
on stderr. Contact
Category, Company and Phone are marked `hand-fill` (never in IFC) and do not fail the exit
code. Exit code 1 means model/data gaps, 2 an unreadable IFC.

* **Attribute** rows are unique on Name + SheetName + RowName. Type properties go on the
  Type row only; a Component row carries only what is set on the occurrence. (Repeating a
  type property on every component makes the CMMS create one attribute per asset.)
* **One workbook is one Facility.** With several `IfcBuilding` the first is written and its
  elements only; the others are listed in Gaps: split the model and write one file per
  building.
* AssetType is never defaulted: furniture types are Movable, other types without
  `COBie_Asset.AssetType` are gaps.

Components are the maintainable assets defined in `fm-asset-data` plus `IfcDoor`,
`IfcWindow` and `IfcFurnishingElement`. Segments, fittings and ports are never
components. Take the exact list from the client's AIR and pass it with
`--component-classes`.

## Check any COBie workbook

Most COBie files on a project are not produced by this script. Check every one before it
is exchanged, not only at handover (a first COBie at practical completion typically fails
on hundreds of rows):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_check.py handover.xlsx
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_check.py stage3.xlsx --stage design --not-required Contact.Phone
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/cobie-handover/scripts/cobie_check.py cobie_csv/ --picklist picklists.csv --format issues > cobie.issues.json
```

A structurally clean workbook can still be empty, so the required fields of the extractor
(Contact Category, Company, Phone; Space Category, FloorName, GrossArea, NetArea; Type
Category, AssetType, Manufacturer, ModelNumber; Component TypeName, Space, SerialNumber) must be
filled. `--stage design` drops Manufacturer, ModelNumber and SerialNumber for an early
exchange; `--not-required Sheet.Column` drops a field the responsibility matrix leaves out.
What was not checked is printed on stderr: run the handover drop without `--stage`.

It also reports missing sheets and columns, Facility row count, duplicate names and Attribute keys, broken references (Space.FloorName, Component.TypeName,
Component.Space, Zone.SpaceNames, System.ComponentNames, every CreatedBy and warranty
e-mail against Contact, Attribute.SheetName and RowName), Space and Component names with a
comma (COBie lists split on it), non-ISO dates, placeholder counts ("n/a",
"tbc"; info only) and values outside the client's picklist (`sheet,column,value` CSV).
`--format issues` gives bim-skills/issues@1 for `bcf-workflow`. A V3 workbook (a Level
sheet) gets the generic checks only.

## Where each field comes from

| COBie field | IFC source (first non-empty wins) |
|---|---|
| Space.FloorName | storey above the space (also for a space inside another space) |
| Space/Type Category | classification reference (Uniclass, OmniClass) on the element, else its type |
| Type.Manufacturer | `Pset_ManufacturerTypeInformation.Manufacturer` |
| Type.ModelNumber | `Pset_ManufacturerTypeInformation.ModelLabel`, then `.ModelReference` |
| Type.ExpectedLife | `Pset_ServiceLife.ServiceLifeDuration` (ISO 8601 `P15Y` → 15, in years) |
| Type.WarrantyGuarantorParts | `COBie_Warranty.WarrantyGuarantorParts`, then `Pset_Warranty.PointOfContact` |
| Type.WarrantyDurationParts | `COBie_Warranty.WarrantyDurationParts`, then `Pset_Warranty.WarrantyPeriod` (`P2Y6M` → 2.5) |
| Type.WarrantyGuarantorLabor, DurationLabor | `COBie_Warranty.*` only (IFC has one warranty set) |
| Type.WarrantyDescription | `COBie_Warranty.WarrantyDescription`, then `Pset_Warranty.WarrantyContent` |
| Component.Space | spaces that contain or reference the component, comma separated |
| Zone.SpaceNames, System.ComponentNames | members of each `IfcZone` and `IfcSystem` |
| Component.SerialNumber, BarCode | `Pset_ManufacturerOccurrence.SerialNumber`, `.BarCode` |
| Component.TagNumber | `Tag` attribute (in a Revit export this is the ElementId: see `fm-asset-data`) |
| ExtIdentifier | `GlobalId` (must stay stable until handover) |

## Fixing gaps

1. **Components with no Space**: equipment is usually contained in storeys. Keep that and
   add a space reference with
   `ifcopenshell.api.spatial.reference_structure(model, products=[...], relating_structure=space)`
   (`assign_container` would move it out of its storey). In Revit, exporting a 3D view with
   "Export only elements visible in view" needs "Export rooms in 3D views" or no `IfcSpace`
   is written; whether equipment is then related to rooms depends on the exporter version
   (unverified), so run the script and add the references for the gaps.
2. **Components outside any room** (roof plant, external lighting): model an external
   `IfcSpace` per floor (for example `L00-EXT`) and reference them to it. Never write the
   floor name in Component.Space unless the client's checker accepts it.
3. **No Category**: classify types with Uniclass `Pr_` codes (`uniclass-omniclass` skill).
4. **Durations**: write `Pset_Warranty.WarrantyPeriod` and
   `Pset_ServiceLife.ServiceLifeDuration` as ISO 8601 durations (`P5Y`), not "5 years".
5. **No manufacturer or serial**: these arrive late from the contractor. Agree a template
   (the Type and Component sheets of this output work) and merge it back into the model
   with `ifc_bulk_edit.py` or the authoring tool, never only in the spreadsheet: the next
   export would overwrite it.

## Limits

* `cobie_extract.py` writes COBie 2.4 only: no V3, no JSON, no Document, Spare, Resource,
  Job, Impact, Assembly, Connection, Coordinate or Issue sheets (most clients require at
  least Document: add it in the FM platform or by hand). One Facility per run.
* Contact category, company and phone, and the Type columns from `Shape` onwards, are
  never in IFC: fill them by hand or in the FM platform. The Contact ones appear in Gaps
  as `hand-fill` and do not fail the exit code.
* Neither script validates Category or AssetType values against a client picklist unless
  you give one, nor can it read the COBie responsibility matrix (pass its exceptions with
  `--not-required`): "n/a" counts as filled and is allowed only where that matrix says so.
* `CreatedOn` is written with a `+00:00` offset; whether every checker accepts the offset
  is unverified, so test one file with the client's checker early.
* Attribute.Category holds the property set name; some templates expect a picklist value
  there (unverified, client-specific).
* Neither is a certified export: the final COBie must pass the client's own checker.

## Pitfalls

* Duplicate type names are the most common rejection: two families with one type name
  become one COBie Type. Clear the Gaps sheet before anything else.
* `CreatedBy` and every guarantor must be an e-mail on the Contact sheet; the extractor
  lists the e-mails but not company or phone.
* Placeholders that pass a checker ("n/a" everywhere) break the CMMS import later.
