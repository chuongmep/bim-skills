---
name: site-logistics
description: Plans construction site logistics with a site model - site layout by phase (hoarding, gates, access roads, laydown, site offices, welfare), tower and mobile crane selection and reach checks, hoists, deliveries and just-in-time staging, temporary works, safety zones and pedestrian routes, and checking the plan in 3D and 4D. Use when the user prepares a site logistics plan, places cranes or laydown areas, checks crane reach and lifting loads against the model, or reviews site layout changes by phase. Not for permanent design (modeling) or the construction schedule logic (4d-scheduling).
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

Lifting plans and crane foundations are designed and approved by competent engineers;
the model supports the plan, it does not replace it.

## 4. Check in 3D and 4D

* Clash the logistics elements with the building and with each other per phase
  (cranes vs building edge, laydown vs excavation, routes vs scaffolds).
* Run the 4D simulation with the logistics elements as temporary tasks
  (`4d-scheduling`): the plan must work for every phase, not only the drawn one.
* Walk through gates, routes and evacuation paths in the model.

## 5. Output

One drawing or view per phase, with a legend, crane data (model, radius, capacities),
key dates, and the list of permits and approvals needed. Update it when the phase
changes and keep the issued versions.
