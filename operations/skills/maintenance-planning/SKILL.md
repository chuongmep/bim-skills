---
name: maintenance-planning
description: "Plans building maintenance with asset data - choosing strategies (run to failure, time-based, condition-based with the P-F interval, predictive, RCM to SAE JA1011), criticality ranking, task libraries and frequencies (manufacturer data, SFG20, statutory inspections), a levelled 52-week PPM schedule script with hours per trade, spare parts, lifecycle replacement forecasting with escalation, NPV and phased backlog, KPIs (PPM and statutory compliance, MTBF, MTTR, backlog) and the frameworks behind them (ISO 55001, ISO 41001, ISO 15686-5, EN 13306, EN 15341). Use when the user sets up planned maintenance from an asset register, builds a PPM schedule, chooses maintenance strategies, forecasts lifecycle replacement costs, writes an asset management plan, or defines FM KPIs. Not for collecting the asset data (see fm-asset-data) or sensor data pipelines (see iot-integration)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Maintenance planning

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Choose a strategy per asset type

Decide by **criticality** (`fm-asset-data`: highest of safety, service, compliance, cost)
and **failure behaviour**, not by habit:

* **Run to failure** only when failure is cheap, safe and visible, and not statutory.
* **Time-based** only for wear-out failures with a known life (filters, belts, lamps) and
  for statutory tasks. Most failures of complex equipment are random, not age-related:
  time-based overhaul of such equipment adds infant-mortality risk after each
  intervention without reducing failures.
* **Condition-based** pays only when the **P-F interval** (from the first detectable sign
  P to functional failure F) is longer than the inspection interval plus the time needed
  to act. Inspect at no more than half the P-F interval (vibration on large fans: weeks to
  months; filter pressure drop: continuous).
* **Predictive** needs failure history and sensor data per failure mode; without both it
  is condition monitoring with a dashboard.
* **RCM** for critical systems: a real RCM meets the SAE JA1011 criteria (functions,
  functional failures, failure modes, effects, consequences, task selection, by trained
  people). A spreadsheet that skips failure modes is a PM review, not RCM.

## 2. Task library

* Each asset type gets tasks with frequency, duration, trade, tools and source:
  manufacturer O&M manual, an industry library (for example SFG20 in the UK) and
  **statutory requirements** (fire systems, lifts, pressure systems, electrical testing).
* Statutory frequencies come from the jurisdiction's regulation, never from cost
  optimisation and never from this skill: cite the regulation per task and keep
  inspection certificates with the asset. Lifts, escalators, pressure vessels, boilers and
  cranes typically need inspection by an accredited body.
* Use **EN 13306:2017** terms (preventive, corrective, condition-based, failure,
  availability) in the strategy, contracts and CMMS so KPIs mean the same to everyone.

## 3. Build the schedule

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/maintenance-planning/scripts/ppm_schedule.py register.csv tasks.csv -o schedule.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/maintenance-planning/scripts/ppm_schedule.py register.csv tasks.csv --last-done done.csv --start 2027-01-04
```

`register.csv`: `asset`, `asset_type`, and `criticality` or the four scores `safety`,
`service`, `compliance`, `cost`. `tasks.csv`: `asset_type`, `task`, `frequency` (ISO
8601 `P1W`, `P3M`, `P1Y`, `P2Y`), `duration_h`, `trade`, `statutory`, `reference`. Output:
one row per visit and week, hours per trade (total, mean and peak week). Start weeks are
levelled per trade, longest tasks first; months are exact 52/12 weeks (a `P1M` task gets
12 visits a year, not 13), and a period that does not divide 52 weeks is phased across
assets so the annual total stays close to 52/period. A P2Y task falls on half the assets
of its type this year. Findings (exit code 1): `no-task`, `critical-no-task`,
`statutory-no-reference`, `duplicate-asset`, `bad-frequency` (including sub-weekly tasks, which
belong on a route), `bad-duration`, `bad-criticality` (not 1-5) and `bad-statutory`.

**Statutory tasks need `--last-done`** (`asset,task,last_done` from the certificates; `--start`
is the first day of week 1). The first visit then falls in a week that ends by last done +
frequency, at most a quarter of the period early, and a task longer than a year goes to the
assets due this year. It reports `overdue`, `no-last-done` (statutory only), `bad-last-done`
and `unknown-last-done`. Load the levelled plan into the CMMS; group visits into routes
by location and trade.

Spare parts: critical spares on site for criticality 4-5 assets, sized on supplier lead
time, not on purchase price.

## 4. Lifecycle and replacement

* Expected life per asset type from manufacturer data and service life tables, adjusted
  for conditions of use with the **ISO 15686** series (part 1: principles and the factor
  method; part 8: reference service life data), then by condition surveys.
* A 10-30 year replacement forecast (cost data: `cost-estimation`):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/maintenance-planning/scripts/replacement_forecast.py assets.csv --start-year 2027 --years 30 \
      --escalation 0.03 --discount 0.05 --phase-overdue 3 --currency EUR --detail events.csv
  ```

  Columns `asset`, `install_date` (date or year), `expected_life` (years or `P20Y`),
  `replacement_cost` (rename with `--*-column`; from the `fm-asset-data` register or the
  COBie Type sheet). An event falls in the calendar year of install date + life (to the
  month). Numbers are read strictly: `1,234.50` is fine, `1.234,50` is refused unless you
  pass `--decimal-comma`. `12.500` can be 12.5 or 12 500: other cells of the file settle it, else
  it is read as 12.5 and listed as ambiguous until `--decimal-point` or `--decimal-comma`
  confirms the format. Rows with unreadable values are listed (exit code 1 for both).
* Life-cycle costing to **ISO 15686-5:2017**: `--discount` gives each event a present value
  and the forecast an NPV, discounted in whole years from the start year (events in the
  start year are not discounted).
* Assets already past their life are the backlog: by default they all fall in the first
  year; `--phase-overdue N` spreads them over N years, oldest first. Present the backlog
  separately and phase it by condition survey, not by the script's order.

## 5. KPIs

| KPI | Meaning |
|---|---|
| PPM compliance | Planned tasks completed on time / planned tasks due |
| Statutory compliance | Statutory tasks completed on time: target 100 %; any miss is an incident, reported item by item, never a KPI dip |
| Reactive ratio | Reactive work orders / all work orders |
| MTBF / MTTR | Mean time between failures / to repair, per asset population |
| Backlog | Open work orders by age and priority |

* Define KPIs as in **EN 15341:2019+A1:2022** when the owner benchmarks (last verified:
  2026-12-17, BSI and AFNOR catalogues).
* MTBF from fewer than about 5 failures per asset type is noise: report it per population,
  not per asset, and do not change a strategy on it.

## 6. Management system and BIM link

* Where the owner runs an asset management system, align the plan with **ISO 55001:2024**
  (requirements; ISO TC 251, last verified: 2026-12-17): the asset management plan,
  criticality and lifecycle decisions are its evidence. For FM-wide management systems
  the frame is **ISO 41001:2018** (Amendment 1:2024 adds climate-change considerations;
  a revision was at DIS stage in 2026; last verified: 2026-12-17).
* Work orders reference the asset tag and the model element (GlobalId), so technicians
  find assets in the model and history by location. Condition and sensor data
  (`iot-integration`) feed condition-based tasks.

## Limits

* `replacement_forecast.py` is a deterministic like-for-like plan: no condition or risk
  adjustment, no residual value, no partial refurbishment, no uncertainty range, and one
  escalation rate for every asset type. One currency; `--currency` only labels it.
* `ppm_schedule.py` levels hours per trade per week; it does not model technician
  calendars, travel, access windows, shutdown dependencies or tasks shorter than a week.
* Without `--last-done`, `ppm_schedule.py` does not know when a task was last done: for
  statutory tasks check that the first visit falls before last inspection date + period, and
  pick the assets for tasks longer than a year from their certificates, not from the script's
  order. Later visits are whole weeks apart, so check periods such as `P1M` against the rule.
* Neither derives statutory frequencies: they come from the jurisdiction's regulation.
* Standards are cited by number and scope only; read the purchased text for definitions.

## Pitfalls

* Mixing a real discount rate with nominal escalation (or the reverse) skews the NPV: pair
  nominal with nominal, or a real rate with `--escalation 0`.
* A decimal-comma register read as decimal-point gives costs 1000 times too small: the
  script refuses or flags such values; do not strip the separators by hand.
* Copying manufacturer frequencies for every asset regardless of duty and criticality
  over-maintains the many and under-maintains the few.
