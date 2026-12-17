---
name: scheduling-fundamentals
description: "Builds sound critical path method (CPM) schedules in any tool - schedule levels (1 summary to 5 detailed), WBS and activity breakdown, activity naming and duration rules, logic (FS, SS, FF, SF), leads and lags, constraints, calendars, resources, critical path and total and free float, milestones, baselines, and the schedule basis document. Use when the user starts or reviews a project schedule, explains CPM concepts, sets a scheduling specification, or asks why a critical path or float looks wrong. Not for tool-specific steps (primavera-p6, ms-project), metric checks of an existing schedule (schedule-quality-check) or linking a schedule to a model (4d-scheduling)."
license: MIT
---

# Scheduling fundamentals

## 1. Schedule levels

| Level | Audience | Content |
|---|---|---|
| 1 | Client, board | Key milestones and phases on one page |
| 2 | Management | Major work by area or discipline |
| 3 | Project controls, contractor | Full CPM network for the whole project; the contract schedule |
| 4 | Site managers | Detailed work for an area or period (look-ahead) |
| 5 | Crews | Daily or hourly tasks |

Roll up lower levels into higher ones through the WBS and codes.

## 2. WBS and activities

* WBS by deliverable and location (building → zone → level → system), consistent with
  the cost breakdown so progress and cost can be compared (`cost-estimation`).
* Activity = verb + object + location: "Pour slab L03 zone B". Unique, readable without
  the WBS path.
* Durations in working days; detailed activities usually ≤ 44 working days or two update
  periods, so progress is measurable. Base durations on quantities ÷ productivity and
  record the basis.
* Milestones have zero duration: contract dates, key handovers, access dates.

## 3. Logic

| Type | Use | Note |
|---|---|---|
| FS | Default: B starts after A finishes | Aim for most relationships |
| SS + lag | Overlapping work (B starts once A is under way) | Pair with an FF for the finish |
| FF + lag | B cannot finish before A | Pair with an SS |
| SF | Rare (shift handovers) | Usually a modelling error |

* Every activity has at least one predecessor and one successor, except the project
  start and finish milestones. Open ends hide the critical path.
* Use lags only for real waiting (curing, approval periods) and say why in a note.
* No redundant links and no logic loops.

## 4. Constraints and calendars

* Drive dates by logic. Use soft constraints (start on or after) for external dates such
  as access or delivery; avoid hard constraints (must start or finish on) because they
  break the network and create false float.
* Show contract dates without fixing them: an MS Project *Deadline*; in P6 the project
  *Must Finish By* date for completion, and for interim dates (P6 has no activity
  deadline field) a contract-date user field or baseline milestone to report variance
  against.
* Calendars: working days, hours per day, holidays and weather allowance; a separate
  calendar for 24/7 activities, curing or approval periods. Mixed calendars change float,
  so check float on links that cross calendars.

## 5. Critical path and float

Total float = slip allowed before the project finish (or a constrained date) moves; free
float = slip allowed before any successor moves. With constraints or several calendars,
define critical as "longest path", not "total float ≤ 0", in tools that offer both.

### When the critical path looks wrong

| Symptom | Likely cause | Check |
|---|---|---|
| Path stops mid-project or jumps | Open ends, or an activity with only SS in or only FF out (dangling) | `schedule-quality-check` missing-logic and dangling metrics |
| Path driven by a date, not work | Hard constraint, or finish-on-or-before used for a contract date | Constraint list; replace with a deadline |
| Float jumps between neighbours | Mixed calendars (lag or activity on a 7-day vs 5-day calendar) | Calendar per activity and lag calendar setting |
| Level of effort or summary on the path | LOE or hammock linked into the network | LOE must not drive; remove logic to/from it |
| SS link but successor finishes before predecessor | SS without the matching FF | Add the FF + lag pair |
| Very high float | Missing successors | High-float metric; add the real successor |
| Negative float | Plan cannot meet a constrained date | Recovery plan; never delete the constraint to hide it |

## 6. Baseline and basis

* Baseline the approved schedule, keep it unchanged, and compare every update against it.
* Write a basis of schedule from [assets/basis-of-schedule.md](assets/basis-of-schedule.md):
  scope, assumptions, calendars, productivity, constraints, exclusions, risks, the
  critical path narrative and the quality-check results with their thresholds.
* Check the network with `schedule-quality-check` before issue; update it with
  `schedule-updating`.

## Pitfalls

* Two unrelated schedules for the same work (a site look-ahead in a spreadsheet beside
  the contract schedule): they diverge within weeks; roll Level 4 up from Level 3.
* Leads (negative lags), or a lag that stands for work ("10 days for formwork"): split the
  activity and model the work.
* Finish-on-or-before (finish no later than) for contract dates counts as a hard
  constraint in DCMA checks and in `schedule-quality-check`; if the specification demands
  it, list each one as an accepted exception in the basis of schedule.
* Calling "total float <= 0" the critical path in a network with constraints or several
  calendars; use longest path.
* Deleting a constraint to make negative float disappear: the date is still owed; show
  the negative float and a recovery plan.
