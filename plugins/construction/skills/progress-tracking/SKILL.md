---
name: progress-tracking
description: "Tracks construction progress against the model and schedule - defining what \"done\" means per element and task, capturing progress (site updates on tablets, photos, 360 capture, drones, laser scans), writing status and dates back to model elements (a script that writes a progress CSV into an IFC property set), planned vs actual in 4D, earned value (SPI, CPI) from model quantities, and progress dashboards and reports. Use when the user measures or reports site progress with BIM, compares planned and actual progress, builds a progress dashboard, or sets up reality capture for progress. Not for building the 4D model (see 4d-scheduling) or checking geometry deviations (see as-built-verification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Progress tracking

## 1. Define progress first

* **Status values** per element, agreed with the planner and the QS, for example
  `Not started`, `In progress`, `Installed`, `Inspected`, `Accepted`, each with a
  definition.
* **Unit of progress:** element, zone or task. Elements give detail; zones are faster to
  update. Match it to the 4D link granularity.
* **Properties** on each element: `Status`, `ActualStart`, `ActualFinish`, `UpdatedBy`,
  `UpdatedOn`, in one project property set such as `CPset_Progress` (the `Pset_` prefix
  is reserved for buildingSMART sets).
* With an IFC 4D schedule, actual task dates also belong in `IfcTaskTime.ActualStart` and
  `ActualFinish` of each `IfcTask` (see `4d-scheduling`).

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
model, or the platform's own layer). With IFC, write the field export back:

```bash
uv run scripts/progress_to_ifc.py model.ifc progress.csv -o model-progress.ifc \
    --status-values "Not started,In progress,Installed,Inspected,Accepted"
```

`progress.csv` has `GlobalId` and one column per property
(`GlobalId,Status,ActualStart,ActualFinish,UpdatedBy,UpdatedOn`; ISO dates). Every column
becomes a text property of `CPset_Progress` (`--pset` to change). The script reports
unknown GlobalIds, duplicate rows (it keeps the newest: latest `UpdatedOn`, else the last
row), status values outside the agreed list and dates that are not ISO, and never
overwrites the input. With `--tasks` it also writes `IfcTaskTime.ActualStart` and
`ActualFinish` of the IfcTasks assigned to the elements (a 4D model from
`link_schedule.py --write-ifc`): the earliest element start, and the latest finish once
every element of the task has one. For one-off edits by selector use `ifc_bulk_edit.py` of the `ifc`
skill (data plugin).

## 4. Analyse

* **Planned vs actual:** the 4D model with actual dates (`4d-scheduling`); show behind,
  on and ahead of plan by colour.
* **Quantities done:** model quantities (`quantity-takeoff`) × status gives quantities
  installed per period, by trade and zone.
* **Earned value:** planned value (PV) from the cost-loaded schedule, earned value (EV)
  from quantities installed × budget rates, actual cost (AC) from accounts. Schedule
  performance SPI = EV / PV, cost performance CPI = EV / AC (below 1 means behind
  schedule or over budget); report them per trade. Explain the method in the report; the
  numbers are only as good as the status updates.

## 5. Report

A weekly page per project: overall percent complete with its basis, behind-plan zones
and trades with reasons, a look-ahead of critical tasks, and photos as evidence. A
dashboard (`powerbi-bim` in the data plugin) reading the model status and the schedule
keeps the numbers out of hand-made slides.

## Pitfalls

* Percent complete by element count overweights small elements: weight by quantity or
  budget and state the basis.
* Status written into an IFC export is gone in the next export: keep the progress CSV as
  the master and re-apply it to each new model revision with `progress_to_ifc.py`.
* GlobalIds change when elements are deleted and re-created in the authoring tool: rows
  reported as unknown GlobalIds are lost progress, not noise.
* "Installed" counted at delivery inflates progress: installed means fixed in its final
  position, as the planner and the QS agreed.
