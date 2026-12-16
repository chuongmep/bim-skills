---
name: schedule-quality-check
description: Checks the quality of a CPM schedule before submission or after each update, using DCMA 14-point style metrics - missing logic, leads, lags, relationship types, hard constraints, high float, negative float, high duration, invalid dates, resources, missed tasks, critical path test and critical path and baseline execution indices - with a script that reads Primavera P6 XER and Microsoft Project XML. Use when the user reviews a schedule from a contractor, prepares a schedule for submission, or wants a pass or fail report on schedule health. Not for building the schedule (scheduling-fundamentals) or the monthly update process (schedule-updating).
---

# Schedule quality check

## 1. Run the script

```
uv run scripts/schedule_check.py project.xer
uv run scripts/schedule_check.py project.xml --format json > schedule-check.json
```

Reads P6 XER and Microsoft Project XML (MSPDI; save as XML from Project). Excludes WBS
summaries, summary tasks and level-of-effort activities. A milestone may open or close the
network. Exit code 0 means all metrics pass, 1 means some fail, 2 means a read error.

## 2. Metrics

| Metric | Script | Common threshold | What a failure means |
|---|---|---|---|
| Missing logic | ✅ | ≤ 5 % | Open ends; float and critical path unreliable |
| Leads | ✅ | 0 | Negative lags hide overlap; split activities instead |
| Lags | ✅ | ≤ 5 % | Hidden work or waiting; justify each |
| Relationship types | ✅ | FS ≥ 90 % | Too many SS/FF; check pairs and SF |
| Hard constraints | ✅ | ≤ 5 % | Dates forced instead of driven by logic |
| High float (> 44 days) | ✅ XER | ≤ 5 % | Missing successors |
| Negative float | ✅ XER | 0 | The plan misses a constrained date; needs a recovery plan |
| High duration (> 44 days) | ✅ | ≤ 5 % | Activities too long to measure progress |
| Invalid dates | ✅ XER | 0 | Actuals after the data date or forecasts before it |
| Resources | Manual | If required | Activities without resources or cost when loading is required |
| Missed tasks | Manual | ≤ 5 % | Baseline finishes before the data date not achieved |
| Critical path test | Manual | Pass | Delay a critical activity; the finish must move by the same amount |
| CPLI | Manual | ≥ 0.95 | (Critical path length + total float) ÷ critical path length |
| BEI | Manual | ≥ 0.95 | Activities completed ÷ activities planned to complete by the data date |

These thresholds follow the common DCMA 14-point practice; the contract or scheduling
specification may set others. Float is read from the XER; Microsoft Project XML has no
reliable stored total float, so check float in Project itself.

## 3. Review the result

1. Fix open ends and leads first; they change every other metric.
2. Review each lag and hard constraint with its reason; remove or document it.
3. Look at the critical path itself: is it continuous from start to finish, does it run
   through the work you expect, and is it driven by logic rather than constraints?
4. Compare with the previous update and the baseline (`schedule-updating`).
5. Report: metric table, examples, actions, owner and due date. Produce it with
   `spreadsheet-builder` or `document-writer`.

Passing every metric does not make a schedule realistic. Check durations, productivity
and sequence with the people who will do the work.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
