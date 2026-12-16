# Basis of schedule - [Project name]

| Item | Value |
|---|---|
| Schedule file and version | [file name, revision, data date] |
| Schedule level | [1-5] and purpose (baseline, update, recovery) |
| Prepared by / approved by | [names, dates] |
| Tool and scheduling options | [P6 / MS Project version; retained logic or progress override; critical = longest path or TF ≤ x; total float as start/finish/smallest] |

## 1. Scope and WBS

[Scope covered, exclusions, WBS structure (deliverable → zone → level → system), link to cost breakdown.]

## 2. Calendars

| Calendar | Days / hours per day | Holidays | Weather allowance | Used for |
|---|---|---|---|---|
| [5d x 8h] | | | | |

## 3. Durations and productivity

| Work type | Quantity source | Productivity (unit/day/crew) | Crews | Source of the rate |
|---|---|---|---|---|
| | | | | |

## 4. Logic, lags and constraints

* Key sequence and its reasons (access, structure, permits, procurement).
* Every lag: activity pair, value, calendar, reason.
* Every constraint and deadline: activity, type, date, contract clause. Contract dates use
  deadlines, not hard constraints.

## 5. Milestones and interfaces

| Milestone | Date | Source (contract clause, client, third party) |
|---|---|---|
| | | |

## 6. Assumptions, risks and exclusions

| # | Assumption or risk | Impact on time | Owner |
|---|---|---|---|
| | | | |

## 7. Critical path narrative

[Activities on the critical path, why they drive, near-critical paths (float < 10 days).]

## 8. Quality check (fill from `schedule-quality-check`)

| Metric | Threshold | Result | Comment |
|---|---|---|---|
| Missing logic | ≤ 5 % | | |
| Leads | 0 | | |
| Lags | ≤ 5 % | | |
| FS relationships | ≥ 90 % | | |
| Hard constraints | ≤ 5 % | | |
| High float (> 44 d) | ≤ 5 % | | |
| Negative float | 0 | | |
| High duration (> 44 d) | ≤ 5 % | | |
| Dangling | ≤ 5 % | | |
| Critical path test | Pass | | |
