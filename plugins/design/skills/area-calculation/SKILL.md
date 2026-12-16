---
name: area-calculation
description: Calculates and reports building areas - measurement standards (IPMS, RICS Code of Measuring Practice, BOMA, national and local rules for gross floor area and construction density), gross versus net versus usable versus saleable area, rules for walls, columns, voids, balconies and shafts, Revit area schemes, area boundary lines, rooms versus areas, room bounding and computation height, area plans and colour schemes, schedules with totals and units, checks (sum of parts equals total, overlaps, unbounded and redundant rooms), and area reports with drawings. Use when the user sets up area plans or room schedules, calculates GFA, NIA or saleable area, checks area figures, or prepares an area report for a client or authority. Not for code compliance as a whole (building-codes) or general sheet setup (revit-documentation).
---

# Area calculation

Area figures drive value, fees, permits and density limits. Every figure must say which
standard it follows and be reproducible from the model.

## 1. Pick the standard first

| Use | Typical basis |
|---|---|
| Permit, planning, density / plot ratio | National building law and local planning regulation (e.g. Vietnamese rules for GFA and construction density) |
| Valuation, leasing, portfolio | IPMS, RICS Code of Measuring Practice, BOMA (market dependent) |
| Sales (residential) | Sales contract / local housing regulation (e.g. carpet vs built-up area) |
| Design brief, space programme | Client's own definitions, written in the brief |

Check the standard and local regulation that applies, and its current edition; record
it on every area schedule. Never mix bases in one total.

## 2. Area types and measurement rules

| Type | Generally measured to | Notes |
|---|---|---|
| Gross (GFA / GIA / GEA) | External face or internal face of external walls (standard decides) | Includes cores, shafts and walls per the rule |
| Net / net internal | Internal face of walls | Excludes cores, plant, structure as the standard says |
| Usable / lettable | Occupiable area per tenant or function | Common-area apportionment per standard |
| Saleable | As defined by contract or regulation | Often includes share of walls or balconies |

Decide and write down, per standard: walls (face, centre, shared), columns (included or
deducted above a size the standard sets), voids and atria (excluded above the floor they
start), balconies, loggias and terraces (excluded, partial or full), shafts and risers
(at each floor or only once), stairs and lifts, plant rooms, basements and parking.
Take any thresholds or factors from the standard text, not from memory.

## 3. Revit setup

| Item | Use |
|---|---|
| Area schemes | One per standard (Gross Building, Rentable, Permit GFA, Saleable); never reuse one for two standards |
| Area plans | One per scheme per level; boundaries drawn or auto-picked from walls |
| Area boundary lines | Placed at the face the standard requires; check after wall changes |
| Areas vs rooms | Areas = measurement per scheme; rooms = functional spaces, finishes, MEP |
| Room bounding | Walls, columns, separation lines; turn off for elements that must not split rooms |
| Computation height | Level offset where room area is cut; set per standard (sloped walls change area) |
| Colour schemes | Fill by area type or department, legend on the sheet |
| Schedules | Area and room schedules with grouping by level and type, totals, unit format |

Modelling detail: `revit-modeling`; sheets and schedule formatting: `revit-documentation`.
For IFC exchange use `IfcSpace` with `Qto_SpaceBaseQuantities` (GrossFloorArea,
NetFloorArea) and state the basis in a property (`ifc`).

## 4. Checks

- [ ] Sum of parts = total per level and per building (schedule totals vs report)
- [ ] No overlapping areas or rooms; no gaps where the standard expects full coverage
- [ ] No unplaced, unbounded ("not enclosed") or redundant rooms or areas
- [ ] Boundaries follow the measured face after the latest wall changes
- [ ] Voids, shafts and double-height spaces counted once, on the correct level
- [ ] Every area has a type / category value; nothing left at default
- [ ] Figures compared with the previous issue; explain changes above a set tolerance

## 5. Area report

Contents: basis of measurement (standard, edition, scheme), summary table by level and
area type, totals, area plans with colour legend and boundary rules shown, exclusions
and assumptions, model version and date, preparer and checker. Issue the plans and the
schedule from the same model version.

## Units

* Model in m² or ft²; set project area units and decimals before scheduling, and never
  convert by hand in the report.
* Round only at the reported total, not per room, unless the standard says otherwise;
  state the rounding rule.
* Revit stores internal values in ft²; exports and API reads need conversion.
* General unit checks: `cad-interop`.
