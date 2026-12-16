---
name: 4d-scheduling
description: Builds 4D construction simulations by linking schedule tasks to model elements - preparing the schedule (WBS that matches model zones, task granularity), preparing the model (zones, pour breaks, temporary works), linking by rules or by a task-id parameter, a script that links and checks task-element links from a CSV schedule and IFC, running the simulation in Navisworks TimeLiner, Synchro or Bonsai, and reviewing sequence, workspace and logistics clashes. Use when the user creates or checks a 4D model, links MS Project or Primavera tasks to BIM elements, or reviews a construction sequence. Not for writing the schedule logic itself or cost (cost-estimation).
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
  e.g. `class=IfcWall;storey=Level 1`, `type=SLB-200`, `Pset_Zone.Zone=A`, `name~CORE`.
  Easy to update when the model changes.
* **Task-id parameter:** each element carries the task id (for example
  `Pset_Construction.TaskId`). Precise, but someone must maintain it.

```bash
uv run scripts/link_schedule.py model.ifc tasks.csv --out links.csv
uv run scripts/link_schedule.py model.ifc tasks.csv --task-property Pset_Construction.TaskId
```

Export the tasks from MS Project or P6 as CSV with `id,name,start,finish[,selector]` and
ISO dates. The script reports elements per task and flags duplicate tasks, bad dates,
tasks with no elements, unlinked elements, elements linked to several tasks and unknown
task ids. Resolve every finding, or record why it is accepted (for example, furniture is
out of scope).

## 3. Simulate

* **Navisworks TimeLiner:** import the schedule (MS Project, P6 XML or CSV), attach with
  rules or search sets that follow the same selectors; set task types (Construct,
  Demolish, Temporary) and appearance.
* **Synchro:** import the schedule and the IFC, link by resource rules or the task-id
  property.
* **Bonsai / IFC:** IfcWorkSchedule, IfcTask and IfcRelAssignsToProcess store the links in
  the IFC itself.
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
