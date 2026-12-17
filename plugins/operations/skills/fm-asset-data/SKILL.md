---
name: fm-asset-data
description: "Defines and delivers asset data for facility management in the client's own format - which assets to register (maintainable, with a criticality), the asset information requirements per asset type (identity, location, system, manufacturer, warranty, maintenance), asset tagging and coding, collecting data through design and construction, an asset register script that extracts and checks assets from IFC, and loading the register into CAFM/CMMS systems (Maximo, Planon, IBM TRIRIGA, others). Use when the user defines FM data requirements, builds or checks an asset register from BIM, sets up asset tagging, or prepares data for a CMMS import. Not for COBie worksheets specifically (cobie-handover) or maintenance strategies (maintenance-planning)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# FM asset data

## 1. Start from the operator

Ask the FM team which system receives the data (CAFM/CMMS), its import template, and
what they maintain. Data nobody uses is cost without value; missing data that the
CMMS needs blocks go-live.

## 2. Asset information requirements

| Group | Typical fields | Source stage |
|---|---|---|
| Identity | Asset tag/code, name, type, classification (Uniclass, OmniClass) | Design |
| Location | Site, building, floor, space | Design |
| System | System name and type (CHW, AHU-1 supply...) | Design |
| Product | Manufacturer, model, serial number, capacity/rating | Construction |
| Dates | Installation date, warranty start and duration, expected life | Construction / handover |
| Maintenance | Maintenance tasks or standard (e.g. SFG20 code), criticality | Handover |
| Documents | O&M manual, datasheet, certificates (links) | Handover |

Write them as a table per asset type in the AIR, and as an **IDS** file so models can be
checked automatically (`ids-authoring` in the data plugin).

## 3. Which assets

Register what is **maintained, inspected or replaced**: plant, terminal devices with
moving parts or filters, lifts, fire and life-safety devices, meters, control devices,
and anything the operator asks for. Give each asset type a **criticality** (impact of
failure on safety, operation, cost); it drives maintenance and spare-parts decisions.

This skill owns the default list of maintainable IFC classes; `asset_register.py` here
and `cobie_extract.py` in `cobie-handover` use it:

| Maintainable by default | Never an asset |
|---|---|
| `IfcEnergyConversionDevice`, `IfcFlowController`, `IfcFlowMovingDevice`, `IfcFlowStorageDevice`, `IfcFlowTerminal`, `IfcFlowTreatmentDevice`, `IfcDistributionControlElement`, `IfcTransportElement` (COBie adds `IfcDoor`, `IfcWindow`, `IfcFurnishingElement`) | `IfcFlowSegment`, `IfcFlowFitting` (pipe, duct, cable runs and fittings), `IfcDistributionPort` |

Walls, slabs and structure are not maintainable assets unless the AIR names them.

## 4. Tagging

* One tag scheme across drawings, model, labels on site and CMMS, for example
  `<building>-<system>-<type>-<number>` (`B1-CHW-PMP-001`).
* The tag is a property on the element (the IFC `Tag` attribute or an agreed property),
  set at design and never reused.
* Physical labels (QR or barcode) on site carry the same tag.

## 5. Extract and check

```bash
uv run scripts/asset_register.py model.ifc --csv assets.csv \
    --require Pset_ManufacturerTypeInformation.Manufacturer \
    --require Pset_ManufacturerTypeInformation.ModelReference \
    --require Pset_ManufacturerOccurrence.SerialNumber
```

One row per asset with tag, class, type, storey, space and systems plus the required
properties. The location is the containing space or storey, else a space the element is
referenced in (`IfcRelReferencedInSpatialStructure`). Findings: missing values, duplicate
tags, assets without a tag or location (exit code 1). The output also gives the
percentage complete per field (`completeness` in JSON, one line in the table). Use
`--class` to set the asset classes from your AIR; the default is the list in §3.

Run it at each information exchange (design stages, construction, handover) and track
the completeness per field and per contractor (run it on each contractor's model).

## 6. Load into the CMMS

* Map the register columns to the CMMS import template; keep the mapping file with
  the project.
* Load into a test environment first, check a sample of assets with the FM team,
  then load to production.
* After handover, the CMMS is the master for asset status; agree how changes flow back
  to the model (if the model is maintained as the AIM).

## Pitfalls

* Serial numbers and barcodes belong to the occurrence (`Pset_ManufacturerOccurrence`),
  manufacturer and model to the type (`Pset_ManufacturerTypeInformation`): a requirement
  on the wrong level fails every element or hides gaps.
* Equipment exported in storeys has a floor, not a room, as its location: add space
  references (`cobie-handover`, Fixing gaps) before the register goes to the CMMS.
* Registering pipe, duct and cable runs floods the CMMS with assets nobody maintains: keep
  to the maintainable classes of section 3.
* Tags assigned at handover do not match drawings and site labels: set them at design and
  never reuse one.
