---
name: building-codes
description: "Supports checking designs against building codes and regulations - identifying applicable codes (national building codes and technical regulations, IBC and NFPA, UK Approved Documents, Eurocodes), building classification, a code-analysis sheet (occupancy, height, area, fire compartments, egress, fire resistance, accessibility, parking, setbacks), turning rules into model checks with parameters, IDS, schedules and rule-based checkers, documentation for authority submission and an assumptions log. Use when the user starts a code analysis, asks which codes apply, builds a compliance checklist or model check from regulations, or prepares a code report for permit submission. Not for area figures (area-calculation) or IDS file details (ids-authoring)."
license: MIT
---

# Building codes

This skill organises code work; it does not replace the code. **The licensed
professional of record and the authority having jurisdiction decide compliance.**
Never state a numeric limit (travel distance, width, rating, height) from memory: take
every value from the current code text and cite clause and edition.

## 1. Identify applicable codes

| Region | Typical sources (names only) |
|---|---|
| US | IBC with local amendments, NFPA standards, ADA, energy code |
| UK | Building Regulations and Approved Documents |
| EU | National building rules; Eurocodes for structure with national annexes |
| Other countries | National building code or technical regulations, national standards, local planning rules |

Check the current edition and amendments, transition rules (which edition applies to
this permit date), local amendments, and project-specific requirements from the
authority or insurer. Record them in a code register: code, edition, clauses used,
date checked, by whom.

## 2. Classification

Classify before checking anything: occupancy / use group per part of the building,
building height and number of storeys (as the code measures them), construction type
or fire resistance class, sprinklers, mixed-use separation. Classification drives most
other requirements; get it confirmed early.

## 3. Code-analysis sheet

| Topic | Record |
|---|---|
| Occupancy | Use per zone, occupant load and the factor used (with clause) |
| Height and area | Height, storeys, floor areas per the code's measurement (`area-calculation`) |
| Fire compartments | Compartment sizes vs allowed, separations, ratings |
| Egress | Number of exits, widths, travel distances, dead ends, stairs, refuge |
| Fire resistance | Elements, required rating, assembly reference |
| Fire systems | Sprinklers, alarm, smoke control, firefighting access |
| Accessibility | Routes, ramps, lifts, accessible toilets, parking |
| Parking | Required vs provided, by use |
| Planning | Setbacks, height limits, density, plot coverage |

Each row: requirement (value + clause), design value, compliant Y/N/TBC, source of
design value (drawing, schedule), notes. Leave the requirement blank with `[from code
clause ...]` until it is read from the text.

Egress is calculated in this order; every factor comes from the code, never from memory:

| Step | Calculation | Requirement |
|---|---|---|
| 1 | Occupant load per zone = area (code's measurement) / occupant load factor, or fixed seats | `[from code clause …]` factor per use |
| 2 | Occupant load per storey and per exit route (add loads that converge) | `[from code clause …]` how loads combine |
| 3 | Number of exits from the load and the use | `[from code clause …]` minimum exits |
| 4 | Egress capacity: required width = load × width per person, not below the minimum width | `[from code clause …]` width per person, minimum |
| 5 | Travel distance measured along the walking path around furniture and walls, to the exit or protected route | `[from code clause …]` limit, sprinkler allowance |
| 6 | Dead ends, common path and exit separation | `[from code clause …]` limits |

## 4. Turn rules into model checks

1. Express each checkable rule as data: element or space, parameter, condition.
2. Add parameters to the model (fire rating, occupancy, occupant load, compartment ID).
3. Check with schedules (filters, conditional formatting), IDS for required properties
   and values (`ids-authoring`, run with `ids-validation`), an IfcOpenShell script for
   simple geometric rules such as door clear width from `OverallWidth` (`ifc`), or a
   rule-based model checker (for example Solibri, or UpCodes for US codes).
4. Keep the rule set versioned with the code edition it was built from.

## 5. Authority submission

* Code report: codes and editions, classification, analysis sheet, deviations and
  alternative solutions with justification, assumptions log.
* Drawings: code plans (compartments, ratings, egress paths, exits, travel distances),
  area plans, life-safety legend.
* Follow the authority's submission format and any required BIM deliverables.

## 6. Assumptions log

| ID | Assumption | Basis | Owner | Status (open / confirmed / rejected) |
|---|---|---|---|---|

Log every interpretation, unclear clause and authority consultation; close each one
before submission or state it in the report.

## Pitfalls

* The edition that applies follows the permit application date and the transition rules,
  not the newest edition; local amendments and authority or insurer requirements can
  override the model code text. Record all of it in the code register (§1).
* Height, storeys and floor area are measured by the code's own definitions, not by Revit
  levels or a leasing area scheme; compute them on the code's basis (`area-calculation`).
* Occupant loads that share an exit route add up: an exit sized for one room alone is
  too narrow (egress step 2).
* Travel distance runs along the walking path around furniture and walls, not as a
  straight line from the far corner.
* A property check (IDS, schedule) proves that a value was entered, not that the geometry
  complies: travel distances and clear widths need dedicated tools or manual checks.

## Rules for the assistant

* Cite code name, edition and clause for every requirement; if unknown, say so.
* Never invent numbers or clause references; ask the user for the code text.
* Present results as "check against clause X", not as a compliance verdict.
