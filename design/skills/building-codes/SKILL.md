---
name: building-codes
description: "Supports checking designs against building codes and regulations - identifying applicable codes (national model building codes, fire codes, accessibility rules, structural design codes, local amendments), prescriptive versus performance-based routes, building classification, a code-analysis sheet (occupancy, height, area, fire compartments, egress, fire resistance, accessibility, parking, setbacks), turning rules into model checks with parameters, IDS, schedules and rule-based checkers, egress_calc.py for occupant load and egress width from IFC spaces with factors the user takes from the code, documentation for authority submission and an assumptions log. Use when the user starts a code analysis, asks which codes apply, builds a compliance checklist or model check from regulations, or prepares a code report for permit submission. Not for area figures (area-calculation), IDS file details (ids-authoring) or structural, energy or acoustic calculations (structural-analysis-exchange, energy-modeling)."
license: MIT
compatibility: "egress_calc.py needs uv and Python 3.10+; dependencies install on first run."
---

# Building codes

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

This skill organises code work; it does not replace the code. **The licensed
professional of record and the authority having jurisdiction decide compliance.**

Rules for the assistant:

* Never state a numeric limit (travel distance, width, rating, height) from memory: take
  every value from the current code text the user supplies, and cite code, edition and
  clause. If the text is not available, say so and leave `[from code clause ...]`.
* Never invent numbers or clause references.
* Present results as "check against clause X", never as a compliance verdict.

## 1. Identify applicable codes

Every jurisdiction layers the same kinds of source; find each layer for the project:

1. The national (or state) building code or technical regulation, often based on a model code.
2. Local amendments and the authority's own rules and interpretations.
3. Standards the code cites (fire testing, accessibility, structural design codes with
   their national annexes, energy).
4. Planning rules (setbacks, height, density) and requirements of the authority having
   jurisdiction, the fire service and the insurer.

Check the current edition and amendments and the transition rules (which edition applies
at this permit date). Record every source in a code register
([assets/code_register.csv](assets/code_register.csv): code, edition, amendments,
jurisdiction, why it applies, clauses used, date checked, by whom, where the text came from).

**Choose the compliance route early.** *Prescriptive* compliance follows the clauses.
A *performance-based* or *alternative solution* route (fire engineering, egress
simulation, smoke modelling) proves equal safety by analysis: it needs a qualified fire
engineer and early agreement with the authority, and it changes what the model must
carry. Decide the route per topic before the analysis sheet is filled.

## 2. Classification

Classify before checking anything: occupancy / use group per part of the building,
building height and number of storeys (as the code measures them), construction type
or fire resistance class, sprinklers, mixed-use separation. Classification drives most
other requirements; get it confirmed early. For mixed use, record the separation
required between each pair of uses as a matrix (use × use → required separation and
rating, with clause): the code's table decides, and it is a required step, not an option.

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
clause ...]` until it is read from the text. Start from
[assets/code_analysis.csv](assets/code_analysis.csv).

Egress is calculated in this order; every factor comes from the code, never from memory:

| Step | Calculation | Requirement |
|---|---|---|
| 1 | Occupant load per zone = area (code's measurement) / occupant load factor, or fixed seats | `[from code clause …]` factor per use |
| 2 | Occupant load per storey and per exit route (add loads that converge) | `[from code clause …]` how loads combine |
| 3 | Number of exits from the load and the use | `[from code clause …]` minimum exits |
| 4 | Egress capacity: required width = load × width per person, not below the minimum width | `[from code clause …]` width per person, minimum |
| 5 | Travel distance measured along the walking path around furniture and walls, to the exit or protected route | `[from code clause …]` limit, sprinkler allowance |
| 6 | Dead ends, common path and exit separation | `[from code clause …]` limits |

Steps 1, 2 and 4 from the model: copy
[assets/egress_factors_template.csv](assets/egress_factors_template.csv), fill one row per
use with the factors and the clause, then run

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/building-codes/scripts/egress_calc.py model.ifc --factors factors.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/building-codes/scripts/egress_calc.py model.ifc --factors factors.csv --use-from pset:Pset_SpaceOccupancyRequirements.OccupancyType --format csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/building-codes/scripts/egress_calc.py model.ifc --factors factors.csv --format issues > egress-issues.json
```

It contains no code values. It reports occupant load and capacity width per space and
per storey (storeys in elevation order), rounds loads up per space unless `--round` says
otherwise (the code decides), and exits 1 when a space use has no factor row, a space
has no usable area, a `--fixed-from` value is not a number of people, GFA and room spaces
are mixed, or no space matches `--predefined-type` (issues@1 for `bcf-workflow`). A space
with a finding is not in the storey load. Storeys with the same name in two buildings are
reported apart (`Tower A / Level 1`). A factors file with a use listed twice, or with a
negative or unreadable number, exits 2.

Only one area basis is summed: sub-spaces aggregated into another IfcSpace are left out
and listed as `nested`; by default GFA spaces are left out when room spaces are present
too, with a `mixed-space-types` finding. Pass `--predefined-type GFA` (or `all`, or a
comma-separated list such as `SPACE,INTERNAL`) when the code measures a different basis.
This is the same rule as `area_check.py`. Exit distribution, converging routes (step 2
across storeys), travel distance and dead ends stay manual.

## 4. Turn rules into model checks

1. Express each checkable rule as data: element or space, parameter, condition.
2. Add parameters to the model (fire rating, occupancy, occupant load, compartment ID).
3. **Validate the inputs first:** a rule check is only as good as the space
   classification, door sizes and wall ratings in the model. Run IDS on the properties
   the rules read (`ids-authoring`, `ids-validation`) **before** any code check.
4. Check with schedules (filters, conditional formatting), an IfcOpenShell script for
   simple geometric rules such as door clear width from `OverallWidth` (`ifc`), or a
   rule-based model checker (for example Solibri).
5. Keep the rule set versioned with the code edition it was built from.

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

## Limits

* No code text or code number is in this skill or its script, and none will be quoted
  from memory; the user supplies the text and the professional of record signs off.
* Not a compliance verdict, and not structural, energy or acoustic design.
* Local amendments and authority interpretations are unknown unless the user provides them.
* Property-based checkers (IDS, schedules, `egress_calc.py`) prove that values exist and
  add up, not that geometry complies. Travel distance needs walking paths (path centre
  lines or a navigation mesh) in a dedicated tool or on drawings; automated results are
  screening, not a substitute for the plan check.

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
* A code check run on unvalidated model data: wrong space uses or missing door widths give
  a clean result that means nothing (§4, step 3).

