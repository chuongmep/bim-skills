---
name: maintenance-planning
description: Plans building maintenance with asset data - maintenance strategies (reactive, planned preventive, condition-based, predictive, reliability-centred), criticality and risk ranking, task libraries and frequencies (manufacturer data, SFG20, statutory inspections), building the planned maintenance schedule in a CMMS, spare parts, lifecycle and replacement forecasting, and KPIs (PPM compliance, MTBF, MTTR, backlog). Use when the user sets up planned maintenance from an asset register, chooses maintenance strategies, forecasts lifecycle replacement costs, or defines FM KPIs. Not for collecting the asset data (fm-asset-data) or sensor data pipelines (iot-integration).
---

# Maintenance planning

## 1. Strategy per asset type

| Strategy | When it fits |
|---|---|
| Reactive (run to failure) | Low criticality, cheap, redundant (e.g. a single light fitting) |
| Planned preventive (time-based) | Statutory items, wear with predictable intervals (filters, belts) |
| Condition-based | Condition can be measured (pressure drop across filter, vibration, oil analysis) |
| Predictive | Enough sensor data and history to forecast failure (large rotating plant) |
| Reliability-centred maintenance (RCM) | Critical systems: analyse failure modes and choose tasks per mode |

Choose by **criticality** (consequence of failure on safety, operation, compliance and
cost) and failure behaviour, not by habit.

## 2. Task library

* Each asset type gets tasks with frequency, duration, skills, tools, and the source:
  manufacturer O&M manual, an industry standard library (for example SFG20 in the UK),
  and **statutory requirements** (fire systems, lifts, pressure vessels, electrical
  testing) from local regulations.
* Statutory tasks are never optional and their frequency comes from the regulation, not
  from cost optimisation. Cite the regulation for each.
* Group tasks into routes (by location and trade) to reduce travel time.

## 3. Build the schedule

1. Asset register (`fm-asset-data`) with types, locations and criticality.
2. Task library mapped to asset types.
3. The CMMS generates work orders by frequency; spread the start dates to level the
   workload across the year.
4. Spare parts: critical spares on site for critical assets, with lead times from
   suppliers.

## 4. Lifecycle and replacement

* Expected life per asset type (manufacturer data, standards such as published service
  life tables), adjusted by condition surveys.
* A 10-30 year replacement forecast: asset, year due, replacement cost (from the cost
  data, `cost-estimation` in the construction plugin), escalation basis.
* Review the forecast yearly with condition data; it is a plan, not a commitment.

## 5. KPIs

| KPI | Meaning |
|---|---|
| PPM compliance | Planned tasks completed on time / planned tasks due |
| Statutory compliance | Statutory tasks completed on time (target 100 %) |
| Reactive ratio | Reactive work orders / all work orders |
| MTBF / MTTR | Mean time between failures / to repair, for critical assets |
| Backlog | Open work orders by age and priority |

Report them monthly with trends, and use them to move asset types between strategies.

## 6. Link to BIM and the twin

* Work orders and history reference the asset tag and the model element (GlobalId), so
  technicians can locate assets in the model and see history by location.
* Condition and sensor data (`iot-integration`) feed condition-based and predictive
  tasks.
