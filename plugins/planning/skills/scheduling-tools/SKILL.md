---
name: scheduling-tools
description: "Helps choose a scheduling tool and move schedules between tools - Primavera P6 Professional and EPPM, Primavera Cloud, Microsoft Project, Asta Powerproject, Synchro 4D, Tilos linear scheduling, Smartsheet and spreadsheet Gantt charts - with a comparison of typical use, strengths and exchange formats (XER, P6 XML, MSPDI XML, MPP, PP), conversion pitfalls (calendars, lag units, constraint mapping, activity IDs, codes, resources, percent complete types), linear and time-location scheduling for roads, rail and pipelines, a checklist and a compare script (counts, relationship and constraint types, dates and float per activity) to verify every conversion. Use when the user selects a planning tool, converts or imports a schedule between tools, or checks that a converted schedule still matches the source. Not for working inside one tool (primavera-p6, ms-project) or CPM concepts (scheduling-fundamentals)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Scheduling tools and exchange

## Comparison

Licensing, pricing and editions change: check vendor terms and the current version.

| Tool | Typical use | Strengths | Exchange formats |
|---|---|---|---|
| Primavera P6 Professional | Contractor and owner schedules on large projects; often required by contract | Multi-project database, activity codes, several float paths, resource and cost loading | XER, P6 XML, MSPDI XML import/export |
| Primavera P6 EPPM | Enterprise, web-based portfolio of projects | Central database, user access control, portfolio reporting | XER, P6 XML |
| Oracle Primavera Cloud | Cloud planning with scenarios and risk | Collaboration, scenario planning | XER and P6 XML import/export (check current support) |
| Microsoft Project (desktop) | Small to medium projects, design and owner schedules | Familiar, quick to build | MPP, MSPDI XML |
| Asta Powerproject | UK and European contractors | Bar chart editing, multiple bars per line, linked 4D options | PP, XER, MSPDI XML |
| Synchro | 4D sequencing and construction simulation | Schedule linked to the model, can also be the master schedule | XER, P6 XML, MSPDI XML, IFC |
| Tilos | Linear / time-location plans | Time-chainage diagrams for roads, rail, pipelines, tunnels | Imports and links P6 and MS Project schedules (check current formats) |
| Smartsheet / spreadsheet Gantt | Simple trackers, look-aheads, small works | Easy to share and fill in | CSV, XLSX; weak or no CPM |

Pick the tool the contract or client requires first, then the one the team can run
well. A spreadsheet Gantt is not a CPM schedule: no float, no driving logic.

## Linear scheduling

For roads, rail, pipelines and tunnels, plan in time-location (chainage on one axis,
time on the other) so production rates, crew spacing and conflicts between crews show
as slopes and gaps. Keep the CPM schedule as the contract schedule; link linear
activities to it by ID, or use a tool that holds both.

## After every conversion

Automate steps 1, 2, 4, 5 and 7 with the compare script (XER or MSPDI on either side):

```
uv run scripts/schedule_compare.py source.xer converted.xml --match name
uv run scripts/schedule_compare.py source.xer converted.xer --format json > compare.json
```

`--match code` pairs P6 Activity ID with Activity ID, or MS Project ID with ID; use
`--match name` across tools, where IDs change. `--tolerance-days` (default 1) sets what
counts as a difference; `--project` picks one project in a multi-project XER. Names used
more than once on a side are not paired (see Pitfalls). Constraints are
counted in one vocabulary (P6 Start On and Mandatory Start both count as must-start-on;
secondary constraints included), so a correct conversion shows no constraint difference. Exit code 0
means no differences, 1 differences found, 2 a read error. The same script compares two
updates of one schedule (`schedule-updating`).

1. Count activities, milestones and relationships (by type) in source and target.
2. Project start, finish and data date are equal.
3. Calendars: same list, same working days; spot-check holidays.
4. Compare start and finish of every activity; list differences over one day.
5. Compare total float per activity; list changes.
6. Compare the critical path (activity list and order).
7. Constraints count by type; lags spot-checked.
8. Codes, WBS and resource totals present.
9. Run `schedule-quality-check` on both and compare the results.
10. Record the conversion settings and the differences accepted.

## Pitfalls

What goes wrong when a schedule moves between tools:

| Item | What goes wrong | Check |
|---|---|---|
| Calendars | Hours per day, holidays and exceptions lost or renamed; tasks fall back to the default calendar | Calendar list and assignments per activity |
| Lags | Stored in hours or minutes; converted with a different hours-per-day; lag calendar differs (P6 has a scheduling option for it) | Sample of SS/FF lags in days |
| Constraints | Types map imperfectly (P6 primary/secondary vs one MS Project constraint; mandatory vs start-on) | Constraint count by type |
| Activity IDs | MS Project ID renumbers; P6 Activity ID is text; MSPDI may carry only Unique ID | Map IDs to a stable text field before export |
| WBS and codes | Outline becomes WBS or flat list; activity codes become custom fields or vanish | WBS levels and code values |
| Summary tasks | MS Project summaries with logic become P6 WBS (logic lost) or dummy activities | No logic on summaries before export |
| Resources and costs | Units, rates, curves and roles differ; often worth re-creating | Totals of units and cost |
| Progress | % complete types (duration, physical, units) map to one type; actuals and remaining duration shift | Data date, actual dates, remaining duration |
| Relationships to other projects | External links dropped | Count of external links |
| Float settings | Critical defined by total float or longest path; open ends handled differently | Critical path list |

Also: `--match name` cannot pair names used more than once ("Pour slab"); rename them or
check `unmatched_duplicates` by hand.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
