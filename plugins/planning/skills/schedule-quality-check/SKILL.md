---
name: schedule-quality-check
description: "Checks the quality of a CPM schedule before submission or after each update, using DCMA 14-point style metrics - missing logic, leads, lags, relationship types, hard constraints, high float, negative float, high duration, invalid dates, resources, missed tasks, critical path test, critical path and baseline execution indices, dangling and out-of-sequence activities - with a script that reads Primavera P6 XER and Microsoft Project XML. Use when the user reviews a schedule from a contractor, prepares a schedule for submission, or wants a pass or fail report on schedule health. Not for building the schedule (scheduling-fundamentals) , the monthly update process (schedule-updating) or comparing two schedules (scheduling-tools)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Schedule quality check

## 1. Run the script

```
uv run scripts/schedule_check.py project.xer
uv run scripts/schedule_check.py multi.xer --project DEMO      # XER with several projects
uv run scripts/schedule_check.py project.xml --format json > schedule-check.json
uv run scripts/schedule_check.py project.xer --contract-finish 2027-12-31   # adds CPLI
```

Reads P6 XER and Microsoft Project XML (MSPDI; save as XML from Project). Excludes WBS
summaries, summary tasks and level-of-effort activities. A milestone may open or close the
network. Day thresholds use each activity's calendar hours per day (XER `CALENDAR`,
MSPDI `MinutesPerDay`); `--hours-per-day` overrides them. Exit code 0 means all metrics
pass, 1 means some fail, 2 means a read error (or several XER projects and no `--project`).

## 2. Metrics

| Metric | Script | Common threshold | What a failure means |
|---|---|---|---|
| Missing logic | ✅ | ≤ 5 % | Open ends; float and critical path unreliable |
| Leads | ✅ | 0 | Negative lags hide overlap; split activities instead |
| Lags | ✅ | ≤ 5 % | Hidden work or waiting; justify each |
| Relationship types | ✅ | FS ≥ 90 % | Too many SS/FF; check pairs and SF |
| Hard constraints | ✅ | ≤ 5 % | Dates forced instead of driven by logic (includes finish-on-or-before / FNLT) |
| High float (> 44 days) | ✅ | ≤ 5 % | Missing successors |
| Negative float | ✅ | 0 | The plan misses a constrained date; needs a recovery plan |
| High duration (> 44 days) | ✅ | ≤ 5 % | Original (baseline) duration, not remaining: XER `target_drtn_hr_cnt`, MSPDI `Baseline/Duration` (else `Duration`, the current planned duration) |
| Invalid dates | ✅ | 0 | Actuals after the data date or forecasts before it |
| Missed tasks | ✅ | ≤ 5 % | Planned finish on or before the data date, not finished by then |
| BEI | ✅ | ≥ 0.95 | Activities completed ÷ activities planned to complete by the data date |
| Dangling (not DCMA) | ✅ | ≤ 5 % | Start not driven (no FS/SS predecessor) or finish drives nothing (no FS/FF successor); a common cause of a wrong critical path |
| Out of sequence (not DCMA) | ✅ | 0 | Started while an FS predecessor is unfinished or an SS predecessor unstarted |
| Resources | Manual | If required | Activities without resources or cost when loading is required |
| Critical path test | Manual | Pass | Delay a critical activity; the finish must move by the same amount |
| CPLI | ✅ with `--contract-finish` | ≥ 0.95 | (Critical path length + total float) ÷ critical path length, in calendar days from the data date to the forecast finish |

These thresholds follow the common DCMA 14-point practice; the contract or scheduling
specification may set others. Total float is read from XER `total_float_hr_cnt` and MSPDI
`TotalSlack` (tenths of a minute). MSPDI lags follow `LagFormat`: elapsed lags are
converted to working hours, percent lags to that share of the predecessor's duration. Missed
tasks and BEI compare with the XER Planned Finish (`target_end_date`) or MSPDI Baseline 0
finish. The script warns and skips them when no planned finish falls before the data date.

## 3. Review the result

1. Fix open ends and leads first; they change every other metric.
2. Review each lag and hard constraint with its reason; remove or document it.
3. Look at the critical path itself: is it continuous from start to finish, does it run
   through the work you expect, and is it driven by logic rather than constraints?
4. Compare with the previous update (`schedule_compare.py` in `scheduling-tools`) and the baseline (`schedule-updating`).
5. Report: metric table, examples, actions, owner and due date. Produce it with
   `spreadsheet-builder` or `document-writer`.

## Pitfalls

* An XER export does not carry the baseline project, so Missed tasks and BEI use the
  Planned Finish; if it was re-planned, export the baseline as its own project first.
* Wrong hours per day in a calendar shifts every day threshold (44 days, lags); check
  the calendars or pass `--hours-per-day`.
* Linking every open end to the finish milestone passes Missing logic but invents float;
  check High float and the critical path afterwards.
* Reporting against DCMA defaults when the scheduling specification sets other
  thresholds; use the specification's numbers.
* Passing every metric does not make a schedule realistic: check durations, productivity
  and sequence with the people who will do the work.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
