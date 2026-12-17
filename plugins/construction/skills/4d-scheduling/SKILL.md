---
name: 4d-scheduling
description: "Builds 4D construction simulations by linking schedule tasks to model elements - preparing the schedule (WBS that matches model zones, task granularity), preparing the model (zones, pour breaks, temporary works), linking by rules or by a task-id parameter, a script that links and checks task-element links from a CSV schedule and IFC, writing IfcWorkSchedule/IfcTask links into the IFC, running the simulation in Navisworks TimeLiner, Synchro or Bonsai, and reviewing sequence, workspace and logistics clashes. Use when the user creates or checks a 4D model, links MS Project or Primavera tasks to BIM elements, or reviews a construction sequence. Not for writing the schedule logic itself, cost (see cost-estimation) or actual progress (see progress-tracking)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# 4D scheduling

## 1. Make the schedule and the model meet

| Schedule side | Model side |
|---|---|
| WBS by zone, level and trade | Zones and levels modelled (a `Zone` parameter, or IfcZone) |
| Tasks no smaller than what the model can show | Elements split at pour breaks and construction joints |
| Temporary works and site tasks | Cranes, scaffolds, formwork, excavation as simple elements |
| Stable task ids (`A1020`) | A task-id parameter, or rules that select elements by class, storey and zone |

Agree the granularity first: a task per pour, per floor and trade, or per area. A 4D model
that is finer than the schedule (or coarser) cannot be read.

## 2. Link

Two methods, both checked by the script:

* **Rules (selectors):** a `selector` column in the task CSV,
  e.g. `class=IfcWall;storey=Level 1`, `type=SLB-200`, `CPset_Zone.Zone=A`, `name~CORE`,
  `Pset_WallCommon.IsExternal=true`. Easy to update when the model changes.
* **Task-id parameter:** each element carries the task id (for example
  `CPset_Construction.TaskId`). Precise, but someone must maintain it.

Name your own property sets with a project prefix (`CPset_`, or `<Org>_4D`): the `Pset_`
prefix is reserved for buildingSMART standard sets.

```bash
uv run scripts/link_schedule.py model.ifc tasks.csv --out links.csv
uv run scripts/link_schedule.py model.ifc tasks.csv --task-property CPset_Construction.TaskId
uv run scripts/link_schedule.py model.ifc p6.csv --date-format %d-%b-%y --write-ifc model-4d.ifc
```

Export the tasks from MS Project or P6 as CSV with `id,name,start,finish[,selector]`.
Dates are ISO (`2027-01-04`) by default; for other exports give a `strptime` pattern:
P6 `01-Jan-27` is `--date-format %d-%b-%y`, MS Project `1/4/27` is `%m/%d/%y` (strip the
weekday, such as `Mon `, first). A time after the date (P6 `01-Jan-27 08:00`) is dropped,
so the same pattern works; use `%d-%b-%y %H:%M` only if you need the time. `--write-ifc`
writes ScheduleStart, ScheduleFinish and ScheduleDuration. Selectors compare booleans case-insensitively and numbers by
value (`Width=200` matches 200.0).

The script links leaf elements only: a curtain wall, stair or assembly is represented by
its parts, which take the storey of their aggregate, and `class=IfcCurtainWall` selects
those parts. It reports elements per task and flags duplicate tasks, bad dates, tasks with
no elements, unlinked elements, elements linked to several tasks, unknown task ids and
`sequence` (a task on a higher storey that starts before a task of the same element class
on a lower storey). Resolve every finding, or record why it is accepted (for example,
furniture is out of scope).

## 3. Simulate

* **Navisworks TimeLiner:** import the schedule (MS Project, P6 XML or CSV), attach with
  rules or search sets that follow the same selectors; set task types (Construct,
  Demolish, Temporary) and appearance.
* **Synchro:** import the schedule and the IFC, link by resource rules or the task-id
  property.
* **Bonsai / IFC:** the IFC itself holds the schedule. An `IfcWorkSchedule` controls its
  tasks (`IfcRelAssignsToControl`); each `IfcTask` has an `IfcTaskTime` (`ScheduleStart`,
  `ScheduleFinish`, later `ActualStart`, `ActualFinish`); the elements a task builds are
  its outputs, linked with `IfcRelAssignsToProduct` (RelatingProduct = the element,
  RelatedObjects = the task); inputs and resources use `IfcRelAssignsToProcess`. In
  IfcOpenShell these are `ifcopenshell.api.sequence.assign_product` and `assign_process`.
  `--write-ifc` writes the schedule, task times and output links this way.
* Use `links.csv` to set the task-id parameter in the authoring model if you want the
  link to survive model updates.

## 4. Review the simulation

* **Sequence:** nothing is built before what supports it; no element appears twice.
* **Workspace:** crews of different trades in the same zone at the same time; crane reach
  and lifting zones; access routes (see `site-logistics`).
* **Progress:** compare planned with actual dates (`progress-tracking`).
* Record the issues as BCF or in the coordination meeting, with the task ids.

## 5. Deliver

A video or a set of dated snapshots per milestone, the link report from the script, and
the list of accepted exceptions. Rerun the script on every schedule or model update.

## Pitfalls

* `ScheduleDuration` written by `--write-ifc` is elapsed calendar days; compared with P6 or
  MS Project working-day durations it shows false differences.
* The `sequence` finding only compares tasks of the same element class across storeys:
  columns built after the slab they carry are not flagged, so review support logic in the
  simulation.
* Navisworks selection sets attached by element break when the model is re-exported;
  attach with search sets on properties (the same selectors) or a task-id parameter.
* Unlinked elements accepted without a recorded reason hide scope missing from the
  schedule: list every exception in the delivery.
