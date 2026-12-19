---
name: area-calculation
description: "Calculates and reports building areas to a named measurement standard - IPMS, RICS Code of Measuring Practice, BOMA or the local rule - gross versus net versus usable versus saleable area, rules for walls, columns, voids, balconies and shafts, Revit area schemes, area boundary lines, rooms versus areas, computation height, schedules, checks and area reports, plus area_check.py to total, compare and check IfcSpace areas per storey and type in an IFC file (issues@1 output for BCF). Use when the user sets up area plans or room schedules, calculates GFA, GIA, NIA or saleable area, checks area figures between issues, or prepares an area report for a client or authority. Not for code compliance as a whole (building-codes), space inventory and occupancy for FM (space-management) or general sheet setup (revit-documentation)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Area calculation

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Area figures drive value, fees, permits and density limits. Every figure must say which
standard it follows and be reproducible from the model. This skill owns the guidance on
measurement standards; other skills (FM, cost, quantity take-off) point here.

## 1. Pick the standard first

| Use | Typical basis |
|---|---|
| Permit, planning, density / plot ratio | The building and planning regulation of the jurisdiction |
| Valuation, leasing, portfolio | IPMS: All Buildings, RICS Code of Measuring Practice 6th edition, BOMA (market dependent) |
| Sales (residential) | Sales contract or local housing regulation (for example carpet vs built-up area, or clear internal area) |
| Design brief, space programme | Client's own definitions, written in the brief |

Record the standard, edition and scheme on every area schedule. Never mix bases in one total.

* **RICS (last verified: 2026-12-17, rics.org Code of Measuring Practice page):** RICS
  says to use the Code of Measuring Practice 6th edition and/or IPMS: All Buildings and to
  document the basis; RICS Property Measurement 2nd edition is archived; a 7th edition of
  the Code was a consultation draft (consultation closed October 2026), not in force. Check
  rics.org for the edition in force before you cite one.
* **BOMA (last verified: 2026-12-17, BOMA and ANSI webstore):** the current office
  standard is BOMA 2024 for Office Buildings, ANSI/BOMA Z65.1-2024 (replaces the 2017
  edition). Other BOMA standards cover other building types; cite the one used.
* **ISO 9836** (definition and calculation of area and space indicators) was withdrawn on
  2024-03-22 with no replacement named by ISO (last verified: 2026-12-17, iso.org). Do not
  cite it as current; if a brief still names it, record that it was withdrawn and agree
  the basis with the client.
* **Local rules:** take the definitions of gross floor area, density and saleable area,
  and every threshold, from the current regulation text the user supplies, never from memory.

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

**Restricted height** (sloped roofs, attics, under stairs): many standards count area
only where the clear height is above a threshold, or count it separately. Treat this as a
decision to record per project, with the clause, and model it as separate areas so the
schedule shows it; never fold it silently into the total.

## 3. Revit setup

| Item | Use |
|---|---|
| Area and Volume Computations (Architecture > Room & Area panel drop-down) | **Room** area boundary for the whole project: *At wall finish*, *At wall center*, *At wall core layer* or *At wall core center*. Most room-area errors come from this setting; pick the one the standard needs and record it. Area plans do not use it |
| Area schemes | One per standard (Gross Building, Rentable, Permit GFA, Saleable); never reuse one for two standards. Gross Building auto-boundaries run along the exterior face of exterior walls; Rentable boundaries follow the area type rules (exterior, store front, major vertical penetration), so check each type |
| Area plans | One per scheme per level; boundaries drawn or auto-picked from walls |
| Area boundary lines | Placed at the face the standard requires; check after wall changes |
| Areas vs rooms | Areas = measurement per scheme; rooms = functional spaces, finishes, MEP |
| Room bounding | Walls, columns, separation lines; turn off for elements that must not split rooms |
| Computation height | Level offset where room area is cut; set per standard (sloped walls change area) |
| Colour schemes | Fill by area type or department, legend on the sheet |
| Schedules | Area and room schedules grouped by level and type, totals, unit format and decimals set in the project units |

Modelling detail: `revit-modeling`; sheets and schedule formatting: `revit-documentation`.

## 4. IFC exchange and `area_check.py`

For IFC exchange use `IfcSpace` with `Qto_SpaceBaseQuantities` (GrossFloorArea,
NetFloorArea) and state the basis in a property (`ifc`). Two facts decide whether the
file can be measured at all:

* **Base quantities must be exported.** Revit's IFC exporter writes `Qto_SpaceBaseQuantities`
  only when *Export base quantities* is on (exporter setup, *Property Sets* tab; check the
  label in the exporter version used). Without it every space reports `missing-quantity`.
* **Ask what each area scheme became.** A Revit export may carry rooms as `IfcSpace`,
  area-scheme areas as `IfcSpace` with `PredefinedType` GFA, or groupings as `IfcZone`.
  Ask the sender, and check with `ifc` queries, before you total anything.

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc                              # NetFloorArea per storey
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc --quantity GrossFloorArea --group-by storey+type
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc --expect-total 18250 --tolerance 0.5 --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc --from-geometry              # quantities missing
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc --format json > issue-P02.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model-P03.ifc --compare issue-P02.json --compare-abs 1
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/area-calculation/scripts/area_check.py model.ifc --format issues > area-issues.json   # for bcf-workflow
```

What it does:

* Converts each quantity with its own `Unit` when it has one, else the file's AREAUNIT.
* Sums one basis only: GFA spaces are left out when room spaces are present too
  (finding `mixed-space-types`; choose with `--predefined-type GFA`, `SPACE`, `all`, ...).
  Sub-spaces aggregated into another space are left out and listed as `nested`.
* Lists storeys in elevation order; storeys with the same name in two buildings stay apart
  (`Tower A / Level 1`).
* Flags spaces without the quantity or with a zero area, net above gross, spaces off any storey, no spaces,
  a total that misses `--expect-total`, and (with `--compare`) groups that moved more
  than `--compare-abs` m² plus `--tolerance` % since a previous `--format json` run.
  The JSON stores `quantity`, `group_by`, `predefined_type` and `type_from`; `--compare`
  refuses (exit 2) a previous run with a different basis instead of reporting false changes.
* `--from-geometry` measures spaces that lack the quantity from their body geometry
  (plan footprint of the space solid) and reports `sources` (quantity vs geometry). That
  figure is the modelled space outline, not a net area to any standard: use it to find
  gaps, not to issue figures.
* `--format issues` writes issues@1 with one issue per space and a stable `data.key`, so
  a re-run updates the same BCF topics.

Exit 0 no findings, 1 findings, 2 bad input.

## 5. Checks

- [ ] Sum of parts = total per level and per building (schedule totals vs report)
- [ ] No overlapping areas or rooms; no gaps where the standard expects full coverage
  (manual: `area_check.py` does not test geometry; check area plans, or run an `ifc_clash`
  duplicate test on IfcSpace)
- [ ] No unplaced, unbounded ("not enclosed") or redundant rooms or areas
- [ ] Boundaries follow the measured face after the latest wall changes
- [ ] Voids, shafts and double-height spaces counted once, on the correct level
- [ ] Every area has a type / category value; nothing left at default
- [ ] Figures compared with the previous issue (`--compare`); explain changes above the
  agreed tolerance

**Tolerance between issues:** agree an absolute plus relative allowance (for example
±1 m² per storey plus 0.5 %, a project choice, not a standard) and state it in the report.
A purely relative tolerance hides real changes on small floors; a purely absolute one
flags noise on large ones.

## 6. Area report

Contents: basis of measurement (standard, edition, scheme), summary table by level and
area type, totals, area plans with colour legend and boundary rules shown, exclusions
and assumptions (restricted height, columns, balconies), model version and date,
preparer and checker. Issue the plans and the schedule from the same model version.

## Limits

* `area_check.py` only adds up the numbers the exporter wrote. It does not re-measure
  boundaries to a standard, find overlaps or gaps, or know which standard or Revit
  boundary setting produced the figures: the result is only as right as the export.
* `--from-geometry` gives the plan footprint of the space solid. It cannot deduct columns,
  apply a restricted-height rule or pick a wall face.
* `IfcZone` groupings and area-scheme semantics are not read; the script works on
  `IfcSpace` only.
* No skill can tell you a threshold or factor of a local regulation: the user supplies
  the text.

## Pitfalls

* The Area and Volume Computations boundary applies to rooms only; area plans follow
  their boundary lines, so a room and an area of the same space differ (§3).
* Room spaces and GFA spaces in one IFC counted together double the total;
  `area_check.py` reports `mixed-space-types` and sums one basis (`--predefined-type`).
* Rounding each room before summing makes the total drift from the schedule: round only
  the reported total, unless the standard says otherwise, and state the rule.
* Revit stores areas in ft² internally whatever the display unit: API reads and some
  exports need conversion, and an IFC quantity may carry its own ft² unit (the script
  reads it). Set project area units and decimals before scheduling; never convert by hand
  in the report. General unit rules: `ifc`.
