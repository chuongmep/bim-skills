---
name: primavera-p6
description: "Works in Oracle Primavera P6 (Professional and EPPM) for construction schedules - EPS, OBS and project setup, WBS, activity types (task dependent, resource dependent, level of effort, WBS summary, milestones), calendars, relationships and lags, constraints, activity codes and user-defined fields, resources and roles, schedule options (retained logic vs progress override, longest path, total float calculation), baselines, updating with the data date, layouts and filters, global change, and XER or P6 XML exchange. Use when the user builds, updates, reviews or exports a schedule in P6, or asks about a P6 setting or XER file. Not for CPM concepts in general (scheduling-fundamentals), Microsoft Project (ms-project) or metric checks (schedule-quality-check)."
license: MIT
compatibility: "Needs Oracle Primavera P6 Professional or EPPM."
---

# Primavera P6

Menu names vary between P6 Professional, EPPM and Primavera Cloud and between versions;
check your version. CPM rules are in `scheduling-fundamentals`.

## 1. Structure

| Item | Use |
|---|---|
| EPS | Company tree of projects (region → client → project) |
| OBS | Responsible managers; controls access |
| WBS | Deliverable and location breakdown inside a project |
| Activity codes | Area, level, trade, phase, responsibility: group and filter without changing WBS |
| UDFs | Extra fields (model element key for 4D, cost code, reference) |
| Calendars | Global, project or resource; set hours per day consistently |

## 2. Activity types

| Type | Use |
|---|---|
| Task dependent | Default; uses the activity calendar |
| Resource dependent | Duration follows resource calendars and availability |
| Level of effort | Supervision, site overheads; spans its links, never on the critical path |
| WBS summary | Rolls up a WBS node; do not use for logic |
| Start / finish milestone | Contract dates, key events, access dates |

## 3. Schedule options (F9 → Options)

| Option | Recommended | Why |
|---|---|---|
| Out-of-sequence progress | Retained logic, unless the contract says otherwise | Progress override hides logic problems |
| Critical activities | Longest path | Total float ≤ 0 misleads with constraints and calendars |
| Compute total float as | Smallest of Start Float and Finish Float | Shows the worst case of start and finish float (they differ with SS/FF lags and in-progress activities) |
| Calendar for lags | Predecessor or 24-hour, as the specification says | Lags change with the calendar used |
| Open ends | Report them; do not ignore | Use `schedule-quality-check` |

Record the options in the basis of schedule; the receiver must use the same ones to get
the same dates.

## 4. Baselines and updates

* Maintain a baseline: Project → Maintain Baselines; assign it as the project baseline
  for bars and variance columns.
* Update: set progress (actual dates, remaining duration, % complete per the defined %
  complete type), move the data date, schedule (F9), then review the critical path and
  float changes (`schedule-updating`).
* Keep each update as a copy or a baseline named by data date for comparison.

## 5. Layouts, filters and global change

* Save layouts for: critical path (longest path filter), near-critical (float ≤ 10 days),
  look-ahead (next 3-6 weeks), and the client report.
* Global change for bulk edits (codes, calendars, UDFs); test on a copy and check the
  count of changed activities.
* Print or export to PDF with a legend, data date and project name on every page.

## 6. Exchange

| Format | Notes |
|---|---|
| XER | Native P6 text export; most common between parties |
| P6 XML | Readable XML; useful for EPPM and integrations |
| MSPDI XML / MPP import | For Microsoft Project; check mapping (`scheduling-tools`) |
| Excel | Bulk edits of activities; re-import carefully with unique IDs |

* Before sending an XER: remove unused global data, check calendars, run
  `schedule_check.py` (in `schedule-quality-check`).
* After importing an XER: compare activity count, relationships, start, finish and the
  critical path with the sender's report.
* For 4D, export activity IDs with a UDF that holds the model key (`4d-scheduling`).

## 7. Reading XER in code

* Python, XER only: `xerparser`. Several formats, or MS Project conversion: MPXJ (Java,
  .NET, Python).
* Compare counts (activities, relationships) and the data date with P6 after parsing.
* Libraries, examples and the XER table layout:
  [references/resources.md](references/resources.md).

## Pitfalls

* Global activity codes and calendars travel with the XER and can overwrite or clash with
  the receiver's database; use project-level ones for exchange.
* XER durations and float are in hours: divide by each activity's calendar hours per day,
  not a fixed 8.
* XER exports are often Windows-1252; reading them as UTF-8 garbles names with accents.
* The receiver gets different dates when it schedules with other options (retained logic,
  float calculation, lag calendar); state the options with every issue.
* Logic on WBS summary or level of effort activities: they roll up or span, they must not
  drive dates.
