---
name: space-management
description: "Manages space data from BIM for operations - area measurement standards (IPMS, BOMA, RICS, national rules) and consistent space boundaries, space classification and coding, department and cost-centre allocation, a space inventory script that totals IFC space areas and finds duplicate numbers and missing or zero areas, space data from Revit rooms or IFC spaces into CAFM/IWMS, occupancy and utilisation analysis, stacking and blocking plans, move management, and keeping space data current. Use when the user measures or reports areas for operation or leasing, builds a space inventory from a model, analyses space utilisation, or plans moves and consolidation. Not for design-stage area schedules (design plugin), asset data (see fm-asset-data) or COBie worksheets (see cobie-handover)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Space management

## 1. One measurement standard

* Choose the standard the owner reports with: **IPMS** (International Property
  Measurement Standards), **BOMA** (office, industrial and others), **RICS** code of
  measuring practice, or national rules. They differ in what is included (walls,
  columns, shafts, balconies), so totals from different standards are not comparable.
* ISO 9836 (area and volume indicators of buildings) is withdrawn by ISO; national
  standards adopted from it may still apply, so confirm which one the owner and authority
  use.
* Write down the rules for boundaries (wall centre, internal face), heights and
  exclusions, and model rooms or areas accordingly.

## 2. Space data model

| Field | Example |
|---|---|
| Space id | `B1-L03-012` (building, floor, number), stable over time |
| Name and type | `Meeting room`, classified (Uniclass SL, OmniClass 13, owner codes) |
| Area by standard | Net, usable, rentable as the standard defines |
| Department / cost centre | For chargeback and planning |
| Capacity | Workstations or seats |
| Status | Occupied, vacant, under refurbishment |

In Revit use **Rooms** (and Areas with an area scheme for the measurement standard);
in IFC use IfcSpace with the classification and quantities. Check the spaces before they
go anywhere:

```bash
uv run scripts/space_inventory.py model.ifc --csv spaces.csv
uv run scripts/space_inventory.py model.ifc --department CPset_FM.Department --format json
```

One row per IfcSpace (number, name, storey, zones, classification, department, area in
m²) and totals per storey, classification, zone and department (`--department` names
your project property). Findings (exit code 1):
`duplicate-number`, `no-number`, `missing-area`, `zero-area` (typically a Revit room
that is not enclosed), `no-storey`, `no-classification`; skip one with
`--ignore`. Areas come from `Qto_SpaceBaseQuantities` (net, else gross), else from any
other quantity set with those names (IFC2X3 exports often use `BaseQuantities`), in the
quantity's or the file's area unit, or from `--area Pset.Prop`.

## 3. Into the CAFM/IWMS

* Export the spaces (`spaces.csv` above, or the COBie Space sheet from `cobie-handover`)
  with the ids, and floor plans as backgrounds (DWG or the system's format).
* The CAFM becomes the master for allocation and occupancy; the model stays the master
  for geometry. Agree how geometry changes after refurbishments come back to the CAFM.

## 4. Utilisation

* Sources: occupancy sensors, badge data, desk and room booking, or observation studies.
* Metrics: peak and average occupancy against capacity, per space type and time; meeting
  room size vs group size; no-shows.
* Aggregate personal data; report by space and team, not by person.

## 5. Planning and moves

* **Stacking** (departments per floor) and **blocking** (areas within a floor) from the
  space data and growth forecasts.
* Move plans: who moves where and when, with the changes to spaces, assets and IT points
  updated in the CAFM on the move date.
* Report the result: area released or saved, cost per m² and per workstation.

## 6. Keep it current

Every refurbishment or change updates the model and the CAFM space data at closeout. Run
a yearly check of areas against the plans; space data that drifts loses trust and is
replaced by spreadsheets.

## Pitfalls

* Space areas are what the authoring tool computed with its boundary rules, not your
  measurement standard: report areas by standard from Revit Areas with an area scheme, or
  measure them to the standard's rules.
* Totals measured to different standards (IPMS, BOMA, RICS) are not comparable: state the
  standard on every report.
* A `zero-area` space is typically a Revit room that is not enclosed: fix the room
  bounding elements, not the number.
* Utilisation reported per person is personal data: aggregate by space and team.
