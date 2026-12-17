---
name: schedule-updating
description: "Runs the schedule update cycle - setting the data date, collecting progress (actual start and finish, remaining duration, percent complete by a defined method), handling out-of-sequence progress with retained logic or progress override, re-forecasting, comparing to the baseline (start, finish and float variance, critical path changes), three to six week look-ahead schedules for site, progress S-curves of planned against actual or earned, the monthly schedule narrative, revision control and when to re-baseline. Use when the user updates a schedule with progress, prepares a look-ahead, a progress S-curve or a monthly schedule report, or asks whether to re-baseline. Not for model-based progress or 4D (progress-tracking, 4d-scheduling) or claims (delay-analysis)."
license: MIT
---

# Schedule updating

Tool steps: `primavera-p6`, `ms-project`. Concepts (data date, float, baselines):
`scheduling-fundamentals`.

## Update cycle

1. **Copy** the last accepted update; name it with the data date (`PRJ_UPD07_2026-11-30`).
2. **Data date:** the cut-off for progress (often month end or a weekly day). All
   actuals are before it, all remaining work after it.
3. **Collect progress** per started or finished activity from site records:

| Field | Rule |
|---|---|
| Actual start / finish | Real dates from diaries, inspections, delivery notes; never planned dates copied |
| Remaining duration | Estimated by the person responsible for the work, in working days from the data date |
| % complete | One method agreed per activity type: physical (measured quantity), duration, or units/steps (e.g. form 30 %, rebar 30 %, pour 40 %). Record it in the plan |
| Not started | Leave dates to logic; no actuals |

4. **Out-of-sequence progress** (a successor started before its predecessor finished):
   *Retained logic* keeps the remaining work of the successor waiting for the
   predecessor; *progress override* ignores the link. Use retained logic by default,
   then fix the logic where the real sequence changed. Record which setting you used.
5. **Schedule** (F9 in P6 / recalculate) and **re-forecast**: review remaining
   durations, add new work, change logic only with a note.
6. **Check** with `schedule-quality-check`: invalid dates (actuals after the data date),
   open ends, dangling and out-of-sequence activities, missed tasks and BEI.
7. **Compare and report** (below), then issue and archive.

## Compare to baseline

Get the numbers from the tool, not by eye:

* With the `scheduling-tools` script: `uv run ../scheduling-tools/scripts/schedule_compare.py UPD06.xer
  UPD07.xer`. It reports activities, relationships and constraints by type, project finish, and every activity
  whose start, finish or total float moved by more than a day. Use it for update to update.
* Against the baseline: P6 layout with *BL Project Start/Finish*, *Variance - BL Project
  Finish Date* and *Total Float* columns, baseline bars on (`primavera-p6`); MS Project
  *Tracking Gantt* with the *Variance* table and *Start/Finish Variance* columns (`ms-project`).

Report:

* Start and finish variance per activity and per milestone.
* Total float change since the last update; activities that became critical or near critical.
* Critical path: list and compare with the last update; explain why it moved.
* Forecast completion vs contract completion and vs last update.
* Logic, duration and constraint changes made this period (a change log).

## Look-ahead (3-6 weeks)

Filter activities starting or running in the next 3-6 weeks; break them down for site
(area, crew, inputs: drawings, materials, permits, inspections). List constraints that
must be removed before each start. The look-ahead must agree with the master schedule;
a spreadsheet works (`spreadsheet-builder`).

## Progress S-curve

* Planned curve from the baseline (cumulative cost, labour hours or weighted %).
* Actual / earned curve from progress at each data date; forecast curve from the update.
* Use the same weights for planned and earned. Explain the gap in the narrative.
* Model-based quantities for earned progress: `progress-tracking`.
* Keep one row per data date, cumulative values, so the chart and the narrative use the
  same numbers:

  ```csv
  period_end,planned_pct,earned_pct,actual_cost,forecast_pct
  2027-01-31,8.0,7.2,410000,
  2027-02-28,15.5,13.9,795000,
  2027-03-31,24.0,,,22.5
  ```

  `planned_pct` comes from the baseline, `earned_pct` from progress at the data date,
  `actual_cost` (optional) from cost reports, `forecast_pct` from the update for future
  periods. Build the line chart with `spreadsheet-builder`.

## Monthly narrative

Data date and update number; forecast completion and key milestones vs baseline and last
update; critical path description; float trend; progress this period and S-curve;
delays and causes with dates (records feed `delay-analysis`); changes to logic and
durations; risks and mitigations; look-ahead summary. Write it with `document-writer`.

## Revision control and re-baselining

* Keep every issued update unchanged.
* The baseline stays fixed. Re-baseline only with written approval (from the client or
  contract administrator), for example after a granted extension of time or a major
  scope change. Keep the original baseline for comparison and record the reason.

## Pitfalls

* Overwriting the last update instead of working on a copy: the update history is the
  evidence for any later delay analysis.
* Typing % complete on duration-type activities: the tool recalculates remaining duration
  from the original estimate; enter remaining duration from the person doing the work.
* Switching between retained logic and progress override from one update to the next
  moves the critical path with no real change; keep one setting and record it.
* Logic or duration changes without a change log: the compare report shows the float
  moved but not why.
* Re-baselining to absorb delay: it erases the variance the client and any claim rely
  on.
