---
name: space-management
description: "Manages space data from BIM for operations - space ids, classification and coding, department and cost-centre allocation, a space inventory script that totals IFC space areas with their net or gross basis and finds duplicate numbers and missing or zero areas (issues JSON for BCF), space data from Revit rooms or IFC spaces into CAFM/IWMS, occupancy and utilisation analysis with a script (frequency, occupancy, utilisation, P90 peak per space type), stacking and blocking plans, move management, privacy of occupancy data, and keeping space data current. Use when the user builds a space inventory from a model, reports space by department or zone for operations, analyses space utilisation or sensor occupancy, or plans moves and consolidation. Not for measurement standards and design-stage area schedules (see area-calculation), asset data (see fm-asset-data) or COBie worksheets (see cobie-handover)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Space management

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Area basis

Measurement standards (IPMS, BOMA, RICS, national rules) and their boundary rules: see
`area-calculation`, which owns them. Here the rule is: **every area figure states its
basis** (net or gross, and which standard) and **net and gross are never totalled
together**.

## 2. Space data model

| Field | Example |
|---|---|
| Space id | `B1-L03-012` (building, floor, number), stable over time |
| Name and type | `Meeting room`, classified (Uniclass SL, OmniClass 13, owner codes) |
| Area by standard | Net, usable, rentable as the standard defines |
| Department / cost centre | For chargeback and planning |
| Capacity | Workstations or seats |
| Status | Occupied, vacant, under refurbishment |

In Revit use **Rooms** (and Areas with an area scheme for the standard); in IFC,
`IfcSpace` with classification and quantities. Check the spaces before they go anywhere:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/space-management/scripts/space_inventory.py model.ifc --csv spaces.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/space-management/scripts/space_inventory.py model.ifc --department CPset_FM.Department --basis net --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/space-management/scripts/space_inventory.py model.ifc --format issues > spaces.issues.json
```

One row per IfcSpace (number, name, storey, zones, classification, department, area in
m², `AreaBasis`) and totals per storey, classification, zone and department. Areas come
from `Qto_SpaceBaseQuantities` (net, else gross), else any quantity set with those names
(IFC2X3 `BaseQuantities`), in the quantity's or the file's area unit, or from
`--area Pset.Prop`. With no AREAUNIT declared the IFC SI default (m²) is assumed, never
the squared length scale. Classification is read from the space, else from its
`IfcSpaceType`. The script **warns when bases are mixed**; `--basis net` or `gross`
takes only that quantity. Findings (exit code 1): `duplicate-number`, `no-number`,
`missing-area`, `zero-area` (typically a Revit room that is not enclosed: fix the room
bounding, not the number), `no-storey`, `no-classification`; skip one with `--ignore`.
`--format issues` gives bim-skills/issues@1 for `bcf-workflow`.

Spaces whose area is already in the total are listed but not added: `PredefinedType` GFA
boundaries and a space inside another counted space (column `Counted`: `yes`, `no: GFA`,
`no: inside 201`).

Zone totals count a space in every zone it belongs to (fire, HVAC and security zones
overlap): report them per zone type, never summed.

## 3. Into the CAFM/IWMS

* Export the spaces (`spaces.csv`, or the COBie Space sheet from `cobie-handover`) with
  the ids, and floor plans as backgrounds.
* The CAFM becomes the master for allocation and occupancy; the model stays the master for
  geometry. Agree how geometry changes after refurbishment reach the CAFM.
* Where the owner runs an FM management system, the space process sits under
  ISO 41001 (`maintenance-planning` §6 has the edition status).

## 4. Utilisation

Sources: occupancy sensors, badge data, desk and room bookings, or observation studies.
Bookings measure demand, not use: a booked room is "used" only if people are present
(for example at least 15 min of a 60 min booking); the difference is the no-show rate.

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/space-management/scripts/utilisation.py observations.csv spaces.csv --hours-per-day 10
```

`observations.csv`: `space_id,start,end,count`; `spaces.csv`: `space_id,capacity[,type]`.
Per space and type: **frequency** (share of available hours with anyone present),
**occupancy** (people-hours / capacity-hours while occupied: room size against group size),
**utilisation** (frequency × occupancy) and **peak** (90th percentile). Intervals weigh by
their length, so bookings and event data of uneven duration are fine. Findings (exit
code 1): `no-capacity`, `duplicate-space`, `unknown-space`, `overlap` (double counting),
`bad-row`, `no-observation` (a room without data is missing from the averages: event sensors
need a row with count 0 for a room that stayed empty) and `over-available` (more occupied than
available hours: 24 h data needs `--hours-per-day 24`).

* Report the P90 peak as well as the mean: consolidation decisions on the mean leave no
  room for peak days.
* The P90 here is per space. A consolidation decision needs the **concurrent** peak: sum
  people across all spaces per time bin, then take the peak of that series.
* Use bins of 15 min or shorter: a 60 min bin with one person counts the whole hour.
* **Privacy:** occupancy data is personal data even when "anonymous". Aggregate to space
  and at least 15 min, report teams of a minimum group size, never individuals.

## 5. Planning and moves

* **Stacking** (departments per floor) and **blocking** (areas within a floor) from the
  space data, utilisation and growth forecasts.
* Move plans: who moves where and when, with spaces, assets and IT points updated in the
  CAFM on the move date. Report area released and cost per m² and per workstation.

## 6. Keep it current

Every refurbishment updates the model and the CAFM space data at closeout; check areas
against the plans yearly. Space data that drifts is replaced by spreadsheets.

## Limits

* `space_inventory.py` reports the areas stored in the IFC, as the authoring tool computed
  them with its own boundary rules. It cannot re-measure to IPMS, BOMA or RICS, detect
  overlapping spaces or check boundaries against walls (`area-calculation` covers
  measurement and its `area_check.py` the design-stage area report).
* `utilisation.py` counts presence per interval; it cannot tell booked from walk-in use,
  compute no-shows without a booking source alongside, or correct sensor miscounts.
  Available hours default to each space's own observed dates × 10 h; `--available-hours`
  is one global value for every space. Give it for a real calendar (holidays, opening
  hours), and keep timestamps consistently offset-aware or naive (rows unlike the majority are
  reported `bad-row` and left out).

## Pitfalls

* Totals measured to different standards, or mixing net and gross, are not comparable:
  state the basis on every report.
* Space numbers reused after a refurbishment break history in the CAFM: retire numbers.
* Utilisation reported per person is personal data: aggregate by space and team.
