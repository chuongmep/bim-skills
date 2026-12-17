---
name: site-logistics
description: "Plans construction site logistics with a site model - site layout by phase (hoarding, gates, access roads, laydown, site offices, welfare), tower and mobile crane selection, a script that checks each element's lift radius and weight against the crane load chart, hoists, deliveries and just-in-time staging, temporary works, safety zones and pedestrian routes, and checking the plan in 3D and 4D. Use when the user prepares a site logistics plan, places cranes or laydown areas, checks crane reach and lifting loads against the model, or reviews site layout changes by phase. Not for permanent design (see the modeling plugin), the construction schedule logic (see 4d-scheduling) or designing lifting plans and crane foundations (competent engineers)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Site logistics

## 1. Inputs

* The site model: boundary, existing buildings and utilities, levels, neighbours,
  roads (from survey and GIS, in the project coordinates, see `shared-coordinates`).
* The building model, simplified, and the schedule with its phases.
* Constraints: working hours, road permits, noise and dust limits, neighbour access,
  utility diversions.

## 2. Layout per phase

Make one layout per phase (enabling works, substructure, frame, envelope, fit-out):

| Element | Check |
|---|---|
| Hoarding and gates | Gate width and turning paths for the largest vehicle; sight lines at the road |
| Access roads and ramps | Load capacity, gradient, wheel wash, one-way loop where possible |
| Laydown and storage | Inside crane reach, close to where the material is used, on firm ground |
| Site offices and welfare | Outside the fall zone of cranes and the building, near the gate |
| Pedestrian routes | Separated from vehicles and lifting zones, with protected entrances |
| Temporary services | Power, water, drainage, lighting, fire points |

Model these as simple, named elements (a `Phase` and `LogisticsType` parameter on each),
so they show in 4D and can be checked.

## 3. Cranes and hoists

* Choose the crane from the **heaviest lift at the longest radius** (precast units, steel
  members, formwork, plant) and the required hook height above the top of the building.
* Check the load chart of the specific crane model and configuration; the chart is the
  manufacturer's, never an estimate.
* Model the slewing radius, the radius of the heaviest lift, and the oversail zones over
  neighbours and roads (permits). With two cranes, check the overlap and set
  anti-collision rules.
* Hoists and loading bays: number by peak workforce and material flow; positions that do
  not block the facade sequence.

### Check every lift against the chart

```bash
uv run scripts/crane_reach.py model.ifc --crane 25.0,40.0 --chart chart.csv \
    --class IfcBeam --class IfcColumn --class IfcSlab --density 2500 --rigging 0.5 --factor 1.1 \
    --hook-height 62 --sling-height 4 --format csv > lifts.csv
```

* `chart.csv` is `radius_m,capacity_t` copied from the manufacturer's chart for the crane
  model, jib length, counterweight and reeving you will use.
* The crane centre and hook height are in the model's engineering coordinates in metres
  (place the crane as an element and read its position, or take it from the site plan).
* `--pick X,Y` gives the pick point; capacity is then read at the larger of the two radii
  (`governing_radius_m`). Run once per pick point.
* Radius goes to the element's bounding-box centre; mass comes from `NetWeight` or
  `GrossWeight` quantities (converted from the model's mass unit), else volume × `--density`
  (kg/m³; one density per run, so run steel and concrete separately). `--rigging` adds
  tonnes for hook block, slings and spreader; `--factor` covers dynamic effects or your
  company's margin.
* Capacity is the chart value at the next chart radius at or beyond the element (no
  interpolation). Findings: `overload`, `out-of-reach`, `hook-height` (element top plus
  slings above the hook), `no-mass`. The output is sorted by utilisation, so the
  critical lifts come first.

Lifting plans and crane foundations are designed and approved by competent engineers;
the script screens the model, it does not replace the plan.

## 4. Check in 3D and 4D

* Clash the logistics elements with the building and with each other per phase
  (cranes vs building edge, laydown vs excavation, routes vs scaffolds).
* Run the 4D simulation with the logistics elements as temporary tasks
  (`4d-scheduling`): the plan must work for every phase, not only the drawn one.
* Walk through gates, routes and evacuation paths in the model.

## 5. Statutory rules

Follow the national construction safety and lifting equipment rules and any local rules on
tower cranes, in the editions in force. Record the statutory inspection certificate of
each crane and hoist, with its expiry date, in the plan.

## 6. Output

One drawing or view per phase, with a legend, crane data (model, radius, capacities),
key dates, and the list of permits and approvals needed. Update it when the phase
changes and keep the issued versions.

## Pitfalls

* The pick radius often governs: a load picked from a truck bay or laydown area further
  from the crane than its set-down point travels through the larger radius; pass `--pick`.
* A load chart for another jib length, counterweight or reeving is a different crane: copy
  the chart for the exact configuration.
* One `--density` per run: steel and concrete in the same run get wrong masses; run them
  separately or use elements with weight quantities.
* Aggregates are checked by their parts: a unit lifted assembled (a prefabricated stair, a
  truss) needs the parent selected alone.
