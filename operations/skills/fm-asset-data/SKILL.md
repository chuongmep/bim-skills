---
name: fm-asset-data
description: "Defines and delivers asset data for facility management in the client's own format - which assets to register (maintainable classes, asset hierarchy, criticality scoring), asset tagging and coding (and why a Revit IFC Tag is not an asset code), collecting data through design and construction, an asset register script that extracts assets from IFC and checks missing values, duplicate tags and serial numbers and locations (issues JSON for BCF), and loading the register into CAFM/CMMS systems (Maximo, Planon, IBM TRIRIGA, others). Use when the user defines FM data requirements, builds or checks an asset register from BIM, sets up asset tagging or criticality, or prepares data for a CMMS import. Not for COBie worksheets specifically (see cobie-handover), the AIR document itself (see eir-air-oir) or maintenance strategies (see maintenance-planning)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# FM asset data

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Start from the operator

Ask the FM team which system receives the data (CAFM/CMMS), its import template and
field rules (lengths, picklists, date format), and what they actually maintain. Data
nobody uses is cost; missing data the CMMS needs blocks go-live. Write the fields per
asset type in the AIR (`eir-air-oir` owns its structure) and as an **IDS** file so models
are checked automatically (`ids-authoring`).

## 2. Which assets

**One asset = one maintainable, replaceable unit with its own tag.** A packaged AHU is
one asset unless the operator maintains its fans and coils separately: then it is a
parent with child assets, and the CMMS hierarchy (Maximo, Planon) must be agreed before
tags are issued.

This skill owns the default list of maintainable IFC classes; `asset_register.py` here
and `cobie_extract.py` in `cobie-handover` use it:

| Maintainable by default | Never an asset |
|---|---|
| `IfcEnergyConversionDevice`, `IfcFlowController`, `IfcFlowMovingDevice`, `IfcFlowStorageDevice`, `IfcFlowTerminal`, `IfcFlowTreatmentDevice`, `IfcDistributionControlElement`, `IfcTransportElement` (COBie adds `IfcDoor`, `IfcWindow`, `IfcFurnishingElement`) | `IfcFlowSegment`, `IfcFlowFitting` (pipe, duct, cable runs and fittings), `IfcDistributionPort` |

Walls, slabs and structure are not assets unless the AIR names them. Two common
additions: **fire doors, shutters and dampers** have periodic statutory inspections, so
add `IfcDoor` (filtered by fire rating) when the operator inspects them (`IfcDamper` is
already in the list as an `IfcFlowController`); and **proxies**: equipment from Revit families with no IFC class mapping exports as
`IfcBuildingElementProxy` and is invisible to any class filter. The script counts proxies
on stderr: fix the mapping in the exporter, not the register.

**Criticality.** Score each asset type 1-5 on safety, service, compliance and cost;
criticality = the **highest** of the four, never the mean (one severe consequence makes
an asset critical). 4 or more means critical spares and a condition-based strategy
(`maintenance-planning`, where `ppm_schedule.py` reads these four scores).

## 3. Tagging

* One tag scheme across drawings, model, site labels and CMMS, for example
  `<building>-<system>-<type>-<number>` (`B1-CHW-PMP-001`), set at design and never reused.
* **The IFC `Tag` attribute of a Revit export is the Revit ElementId**, not an asset
  code: the exporter writes the ElementId unless an `IfcTag` parameter overrides it
  (Autodesk revit-ifc source, `NamingUtil.GetTagOverride`; last verified: 2026-12-17).
  So a Revit export has a numeric Tag on every element and "no tag" never fires. Either
  map the asset tag to `IfcTag` in Revit, or keep it in an agreed property (for example
  `Pset_ManufacturerOccurrence.AssetIdentifier` or `CPset_FM.AssetTag`) and check that
  with `--tag`.
* Physical labels (QR or barcode) carry the same tag.

## 4. Extract and check

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/fm-asset-data/scripts/asset_register.py model.ifc --csv assets.csv --tag CPset_FM.AssetTag \
    --require Pset_ManufacturerTypeInformation.Manufacturer \
    --require Pset_ManufacturerTypeInformation.ModelReference \
    --require Pset_ManufacturerOccurrence.SerialNumber \
    --unique Pset_ManufacturerOccurrence.SerialNumber
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/fm-asset-data/scripts/asset_register.py model.ifc --tag CPset_FM.AssetTag --format issues > assets.issues.json
```

One row per asset with tag, class, type, storey, space and systems plus the required
properties. Location is the containing space or storey, else a space the element is
referenced in. Findings (exit code 1): `missing-value`, `duplicate-tag`,
`duplicate-value` (a `--unique` property repeated), `no-tag`, `no-location`; a run that
matches no asset also exits 1. The output gives the percentage complete per field;
`--format issues` writes bim-skills/issues@1 with a stable key per finding for
`bcf-workflow`. `--class` sets the classes from your AIR and **replaces** the list in §2: to add
`IfcDoor`, repeat the default classes you still need. The
script warns when most tags are plain integers (a Revit ElementId).

Run it at each exchange (design stages, construction, handover) and on each
contractor's model; track completeness per field and per contractor.

## 5. Load into the CMMS

* Map register columns to the import template (field lengths, picklists, date format) and
  keep the mapping file with the project; load a test environment first and check a
  sample of assets on site with the FM team.
* After handover the CMMS is the master for asset status; agree how changes flow back to
  the model if the model is kept as the AIM.

## Limits

* Reads IFC only, and trusts the IFC class: a misclassified proxy is invisible, and a
  pump modelled as a generic `IfcFlowMovingDevice` is reported as such.
* Checks presence and uniqueness, not formats: dates, picklist values and lengths of the
  CMMS template are not validated (an IDS with value restrictions does that:
  `ids-validation`).
* No parent/child hierarchy: every element is a flat row. Aggregated assemblies
  (`IfcElementAssembly`) are not rolled up.
* Property values are read with type inheritance: a value on the type passes every
  occurrence (see Pitfalls).

## Pitfalls

* A serial number or barcode set on the **type** passes every occurrence with the same
  value: they belong on the occurrence (`Pset_ManufacturerOccurrence`); add `--unique`
  for them. Manufacturer and model belong on the type.
* Equipment exported in storeys has a floor, not a room: add space references
  (`cobie-handover`, Fixing gaps) before the register goes to the CMMS.
* Registering pipe, duct and cable runs floods the CMMS with assets nobody maintains.
* Tags issued at handover never match drawings and site labels: issue them at design.
