---
name: scheduling-fundamentals
description: Builds sound critical path method (CPM) schedules in any tool - schedule levels (1 summary to 5 detailed), WBS and activity breakdown, activity naming and duration rules, logic (FS, SS, FF, SF), leads and lags, constraints, calendars, resources, critical path and total and free float, milestones, baselines, and the schedule basis document. Use when the user starts or reviews a project schedule, explains CPM concepts, sets a scheduling specification, or asks why a critical path or float looks wrong. Not for tool-specific steps (primavera-p6, ms-project), metric checks of an existing schedule (schedule-quality-check) or linking a schedule to a model (4d-scheduling).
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

Roll up lower levels into higher ones through the WBS and codes; never maintain two
unrelated schedules for the same work.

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
* Avoid leads (negative lags). Use lags only for real waiting (curing, approval periods)
  and say why in a note; split the activity if the lag hides work.
* No redundant links and no logic loops.

## 4. Constraints and calendars

* Drive dates by logic. Use soft constraints (start on or after) for external dates such
  as access or delivery; avoid hard constraints (must start or finish on) because they
  break the network and create false float.
* Use deadlines or finish-on-or-before milestones to show contract dates without fixing
  them.
* Calendars: working days, hours per day, holidays and weather allowance; a separate
  calendar for 24/7 activities, curing or approval periods. Mixed calendars change float,
  so check float on links that cross calendars.

## 5. Critical path and float

* **Total float:** how far an activity can slip without delaying the project finish (or a
  constrained milestone).
* **Free float:** how far it can slip without delaying any successor.
* Critical path = longest path to finish; with constraints use "longest path", not
  "total float ≤ 0", in tools that offer both.
* Very high float usually means missing successors; negative float means the plan cannot
  meet a constrained date.

## 6. Baseline and basis

* Baseline the approved schedule, keep it unchanged, and compare every update against it.
* Write a basis of schedule: scope, assumptions, calendars, productivity, constraints,
  exclusions, risks and the critical path narrative.
* Check the network with `schedule-quality-check` before issue; update it with
  `schedule-updating`.
