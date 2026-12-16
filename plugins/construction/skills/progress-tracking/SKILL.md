---
name: progress-tracking
description: Tracks construction progress against the model and schedule - defining what "done" means per element and task, capturing progress (site updates on tablets, photos, 360 capture, drones, laser scans), writing status and dates back to model elements, planned vs actual in 4D, earned value from model quantities, and progress dashboards and reports. Use when the user measures or reports site progress with BIM, compares planned and actual progress, builds a progress dashboard, or sets up reality capture for progress. Not for building the 4D model (4d-scheduling) or checking geometry deviations (as-built-verification).
---

# Progress tracking

## 1. Define progress first

* **Status values** per element, agreed with the planner and the QS, for example
  `Not started`, `In progress`, `Installed`, `Inspected`, `Accepted`. A status needs a
  definition (installed means fixed in final position, not delivered).
* **Unit of progress:** element, zone or task. Elements give detail; zones are faster to
  update. Match it to the 4D link granularity.
* **Properties** on each element: `Status`, `ActualStart`, `ActualFinish`, `UpdatedBy`,
  `UpdatedOn` (one property set, for example `Pset_Progress`).

## 2. Capture

| Method | Good for | Watch out |
|---|---|---|
| Site updates in the field tool (`field-bim`) | Element or zone status, daily | Discipline: someone owns the update |
| Photos linked to locations | Evidence, disputes | Volume; name and date them automatically |
| 360 capture (walk-through) | Interior progress, comparing with the model | Needs alignment to the model |
| Drone photogrammetry | Earthworks, structure, roofs, site logistics | Permits, weather, accuracy checks |
| Laser scanning | Precise progress and quality (`as-built-verification`) | Processing time and cost |
| Automatic AI progress tools | Large repetitive projects | Check accuracy on a sample before trusting |

## 3. Write status back

Update the status properties on the elements (in the authoring model, the federated
model, or the platform's own layer). With IFC, use the `ifc` skill in the data
plugin to write a CSV of `GlobalId, Status, ActualFinish` back to the model.

## 4. Analyse

* **Planned vs actual:** the 4D model with actual dates (`4d-scheduling`); show behind,
  on and ahead of plan by colour.
* **Quantities done:** model quantities (`quantity-takeoff`) × status gives quantities
  installed per period, by trade and zone.
* **Earned value:** planned value from the cost-loaded schedule, earned value from
  quantities installed × rates, actual cost from accounts; SPI and CPI per trade.
  Explain the method in the report; the numbers are only as good as the status updates.

## 5. Report

A weekly page per project: overall percent complete with its basis, behind-plan zones
and trades with reasons, a look-ahead of critical tasks, and photos as evidence. A
dashboard (`powerbi-bim` in the data plugin) reading the model status and the schedule
keeps the numbers out of hand-made slides.
