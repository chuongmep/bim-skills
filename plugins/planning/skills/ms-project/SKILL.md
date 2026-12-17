---
name: ms-project
description: "Builds and maintains construction schedules in Microsoft Project desktop - auto-scheduled tasks, project, task and resource calendars, summary tasks and outline as WBS, links and lags, constraints and deadlines, durations, task types and effort-driven scheduling, resources and costs, baselines, tracking against a status date, views and filters for critical path and slack, reports, MSPDI XML export for exchange and checking, differences from Project for the web and Planner, and common errors. Use when the user creates, reviews, updates or exports a schedule in MS Project (.mpp or XML). Not for CPM theory (scheduling-fundamentals), DCMA-style checks (schedule-quality-check) or Primavera (primavera-p6)."
license: MIT
compatibility: "Needs Microsoft Project desktop (Windows)."
---

# Microsoft Project for construction schedules

Concepts (logic, float, calendars, baselines) live in `scheduling-fundamentals`; this
skill is how to do them well in MS Project desktop.

## Set up

| Setting | Do |
|---|---|
| Task mode | **Auto Scheduled** for every task (File > Options > Schedule: new tasks Auto). Manual tasks ignore logic and calendars; use them only for placeholders, then convert. |
| Project calendar | Working days, hours per day and holidays of the site. Set *hours per day / week* in Options to match, or day durations convert wrongly. |
| Task calendars | For work with different hours (night shifts, curing over weekends); tick *Scheduling ignores resource calendars* only on purpose. |
| Resource calendars | Crew availability; they drive work when resources are assigned. |
| Start date | Project Information: schedule from Start (not from Finish), status date set. |

## Structure and logic

* **Outline = WBS:** summary tasks by zone, level and trade; indent with Alt+Shift+Right.
  Show the WBS code (or a custom outline code) and keep a stable activity ID in a text
  field (see Pitfalls).
* **Links on detail tasks only**, never on summary tasks. Every task has a predecessor
  and a successor except start and finish milestones.
* **Link types:** FS by default; SS/FF with a lag where work overlaps. Lags are in
  working time unless typed as elapsed (`3ed`). Avoid negative lags; split the task.
* **Constraints:** keep *As Soon As Possible* and drive dates with logic. Use a
  **Deadline** for a contractual date (indicator when missed, affects slack) instead
  of *Must Finish On*. Hard constraints only for fixed external dates, with a note.

## Durations and resources

* Durations in working days; estimated durations (`5d?`) are cleared before baseline.
* **Task type:** Fixed Duration for most construction tasks (duration from the method,
  not from crew size); Fixed Work / effort-driven only when crew size really changes
  duration. Turn off *effort driven* by default to avoid surprises when assigning.
* **Resources and costs** are worth it when you need histograms, crew levelling or cost
  loading for an S-curve; otherwise use a text field for trade/crew and keep it light.
  Do not level automatically; review over-allocations and fix by logic. Costs: see
  `cost-estimation`.

## Baseline and tracking

* **Set Baseline** (Project > Set Baseline) once logic is checked and approved. Baseline
  (0) plus Baseline 1-10 give 11 sets; Baseline (0) drives the variance columns; record which number is the approved baseline. *Clear
  Baseline* only for errors before approval.
* **Status date** (Project Information) = data date. Update with *Update Project* or the
  Tracking table: actual start, actual finish, remaining duration. Prefer actuals and
  remaining duration over typing % complete, which recalculates remaining duration
  from the original estimate.
* Options > Advanced > Calculation: move completed parts after status date back,
  move incomplete parts before status date forward, so nothing is planned in the past.
* Update cycle and reporting: `schedule-updating`.

## Views and reports

| Need | How |
|---|---|
| Critical path | Gantt Chart Format > Critical Tasks; filter *Critical*; set *tasks are critical if slack is less than or equal to* 0 (Options > Advanced) |
| Several critical paths | Options > Advanced > *Calculate multiple critical paths* |
| Float | Insert *Total Slack* and *Free Slack* columns; group or sort by Total Slack |
| Driving logic | Task Path (Format tab) highlights driving predecessors |
| Variance | Tracking Gantt; table *Variance*; Start/Finish Variance columns |
| Reports | Report tab (Critical Tasks, Late Tasks, Cost Overview), or export to Excel and use `spreadsheet-builder` |

## Exchange and checking

* **File > Save As > XML (MSPDI)** carries tasks, links, lags, calendars, constraints,
  baselines and resources; it is the format `schedule-quality-check` and `schedule_compare.py`
  (`scheduling-tools`) read, and that P6, Asta and Synchro import. Navisworks TimeLiner:
  use MPX, CSV or the Microsoft Project data source (needs Project installed; check your
  version), see `4d-scheduling`.
* Export a CSV with ID, name, start, finish for `4d-scheduling`.
* Keep the .mpp as master; send PDF with the legend, status date and baseline named.

## Desktop vs online

Last verified: 2026-12.

* Project Online (PWA) was retired on 30 Sep 2026. Schedules still held there must be
  exported (to .mpp or MSPDI) before access ends.
* Project for the web is now Planner (Premium plan). It has fewer scheduling features
  (calendars, constraint types, baselines, no MSPDI export).
* Project desktop and Project Server Subscription Edition continue.

Use the desktop .mpp or MSPDI XML for contract schedules; most contract submissions
require them.

## Pitfalls

* Task does not move with its predecessor: it is manually scheduled or constrained; set
  Auto Scheduled and *As Soon As Possible*.
* Durations like 0.6d: hours per day in Options do not match the project calendar.
* Critical path breaks after an update: open ends, constraints, or *Mark on Track* used
  instead of actual dates and remaining duration.
* Dates jump when resources are assigned: the task is effort driven; set Fixed Duration
  and clear *Effort driven*.
* Progress in the future or work left in the past: no status date, or the reschedule
  options in Calculation are off.
* Referencing tasks by *ID*: it renumbers when rows move; use *Unique ID* or a text field.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
