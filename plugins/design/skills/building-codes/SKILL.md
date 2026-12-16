---
name: building-codes
description: Supports checking designs against building codes and regulations - identifying applicable codes (national building codes such as the Vietnamese QCVN series, IBC and NFPA, UK Approved Documents, Eurocodes), building classification, a code-analysis sheet (occupancy, height, area, fire compartments, egress, fire resistance, accessibility, parking, setbacks), turning rules into model checks with parameters, IDS, schedules and rule-based checkers, documentation for authority submission and an assumptions log. Use when the user starts a code analysis, asks which codes apply, builds a compliance checklist or model check from regulations, or prepares a code report for permit submission. Not for area figures (area-calculation), IDS file details (ids-authoring) or Vietnamese BIM requirements (vietnam-bim).
---

# Building codes

This skill organises code work; it does not replace the code. **The licensed
professional of record and the authority having jurisdiction decide compliance.**
Never state a numeric limit (travel distance, width, rating, height) from memory: take
every value from the current code text and cite clause and edition.

## 1. Identify applicable codes

| Region | Typical sources (names only) |
|---|---|
| Vietnam | National technical regulations (QCVN series, e.g. QCVN 06 on fire safety), standards (TCVN), local planning rules |
| US | IBC with local amendments, NFPA standards, ADA, energy code |
| UK | Building Regulations and Approved Documents |
| EU | National building rules; Eurocodes for structure with national annexes |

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

## 4. Turn rules into model checks

1. Express each checkable rule as data: element or space, parameter, condition.
2. Add parameters to the model (fire rating, occupancy, occupant load, compartment ID).
3. Check with schedules (filters, conditional formatting), IDS for required properties
   and values (`ids-authoring`, run with `ids-validation`), or a rule-based model checker.
4. Geometric rules (travel distance, clear width) need dedicated tools or manual checks;
   do not treat a property check as proof of geometry.
5. Keep the rule set versioned with the code edition it was built from.

## 5. Authority submission

* Code report: codes and editions, classification, analysis sheet, deviations and
  alternative solutions with justification, assumptions log.
* Drawings: code plans (compartments, ratings, egress paths, exits, travel distances),
  area plans, life-safety legend.
* Follow the authority's submission format and any required BIM deliverables
  (Vietnam: `vietnam-bim`).

## 6. Assumptions log

| ID | Assumption | Basis | Owner | Status (open / confirmed / rejected) |
|---|---|---|---|---|

Log every interpretation, unclear clause and authority consultation; close each one
before submission or state it in the report.

## Rules for the assistant

* Cite code name, edition and clause for every requirement; if unknown, say so.
* Never invent numbers or clause references; ask the user for the code text.
* Present results as "check against clause X", not as a compliance verdict.
