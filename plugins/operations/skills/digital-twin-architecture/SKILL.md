---
name: digital-twin-architecture
description: "Designs digital twins of buildings and infrastructure that serve real use cases - starting from use cases and value, maturity levels, the reference architecture (data sources, integration, semantic model, storage, analytics, visualisation, actions), choosing platforms with a weighted evaluation matrix and a proof-of-concept checklist (Autodesk Tandem, Bentley iTwin, Azure Digital Twins with DTDL, AWS IoT TwinMaker, open-source stacks), ISO/IEC 30173 terms and ISO 19650-3 for the operational phase, BIM as the spatial backbone, data ownership, security and governance, and a phased roadmap. Use when the user plans, scopes or reviews a digital twin, compares twin platforms, or writes a twin architecture or roadmap. Not for sensor connectivity details (iot-integration) or the semantic model itself (brick-haystack)."
license: MIT
---

# Digital twin architecture

## 1. Use cases first

A twin is justified by decisions it improves. Write 3-5 use cases with owner, decision,
data needed and value, for example:

| Use case | Decision | Data | Value |
|---|---|---|---|
| Energy optimisation | Setpoints and schedules | Meters, BMS points, occupancy, weather | kWh and cost saved |
| Space utilisation | Consolidate or reassign space | Occupancy sensors, bookings, space data | m² released |
| Predictive maintenance | When to service critical plant | Vibration, run hours, alarms, history | Downtime avoided |
| Comfort and IAQ | Where to act on complaints | Temperature, CO2, humidity per zone | Fewer complaints |

Start with one or two use cases that have data available and an owner who will act.

## 2. Maturity

Describe the target level honestly: a **descriptive** twin (model + live data in context)
is the usual first step; **diagnostic** (why), **predictive** (what will happen) and
**prescriptive/autonomous** (act) need data history, analytics and trust in the outputs.

## 3. Reference architecture

| Layer | Content | Examples |
|---|---|---|
| Sources | BIM/AIM, BMS, IoT sensors, meters, CMMS, booking, ERP | IFC, BACnet, Modbus, MQTT, APIs |
| Integration | Connectors, gateways, ETL, event streams | IoT hubs, edge gateways, integration platforms |
| Semantic model | What each data point is and where | Brick, Haystack, DTDL, IFC |
| Storage | Timeseries, graph, documents, model | Time-series DB, graph DB, CDE |
| Analytics | Rules, KPIs, fault detection, ML | Python, platform analytics |
| Visualisation | 3D model with data, dashboards | Tandem, iTwin, web viewers, Power BI |
| Action | Work orders, alerts, control setpoints | CMMS, BMS write-back (with safeguards) |

**BIM is the spatial backbone:** spaces, assets and systems with stable ids (GlobalId,
asset tag) are the keys that join all other data.

## 4. Choosing a platform

Score each platform against the use cases with weights agreed with the owner before
the demos (scores 1-5, weighted sum; a "must" that fails rules the platform out). The
matrix below is in [assets/platform-scoring.csv](assets/platform-scoring.csv), with
a score column per platform:

| Criterion | Weight (example) | What to check |
|---|---|---|
| Use-case fit | 25 % | Each chosen use case shown with the owner's data, not a vendor demo |
| Data sources | 15 % | BACnet, Modbus, MQTT, meters, CMMS, booking connectors; edge gateway |
| Semantic model | 10 % | Brick, Haystack, DTDL or own; import and export of the model |
| BIM / IFC | 10 % | IFC import (schema, size), GlobalId kept, model updates without re-linking |
| Openness | 15 % | APIs, bulk export of data and model, standard formats (exit plan) |
| Security and hosting | 10 % | Certifications (ISO 27001, SOC 2), hosting region, SSO, OT access model |
| Cost | 15 % | Licence model (per m², per point, per user), integration effort, 5-year total |

Check each vendor's product status: platforms change fast. AWS ended IoT Analytics
(December 2025) and IoT Events (May 2026); the status of AWS IoT TwinMaker, which a
reseller reported as closed to new customers, is unverified, so check the
[AWS product lifecycle page](https://aws.amazon.com/products/lifecycle) before choosing it
(Last verified: 2026-12).

**Proof of concept** (one building, before a portfolio decision):

* 8-12 weeks, one or two use cases, a fixed data scope (named BMS points, meters, model).
* Success criteria written before it starts: data latency and completeness (for example
  95 % of points live), the use-case result (a decision made or kWh found), effort to add
  a second building, and the users' verdict.
* Exit review: go, change platform, or stop; keep the data and mappings either way.

## 5. Governance and security

* Data ownership and access per data set; who may change setpoints from the twin.
* OT security: segregate building networks, no direct internet exposure of BMS,
  follow IEC 62443 practices, least privilege for integrations.
* Personal data (occupancy, badges) under privacy law: aggregate, minimise, inform.
* Keep the AIM updated: changes in the building must reach the model, or the twin
  drifts from reality. ISO 19650-3 sets the information management process for the
  operational phase (AIR, AIM, trigger events); use it for the twin's data governance.
* Use the terms of ISO/IEC 30173:2023 (digital twin concepts and terminology) in the
  architecture document, so "twin", "entity" and "synchronisation" mean one thing.

## 6. Roadmap

Phase 1: one building, one or two use cases, data foundation (asset register, semantic
model, data pipeline). Phase 2: more use cases and analytics. Phase 3: portfolio and
automation. Each phase has success measures from the use cases, reviewed before the next.

## Pitfalls

* Choosing the platform before the use cases: a vendor demo on sample data proves
  nothing; score platforms on the owner's data and use cases.
* GlobalIds change when elements are re-created in the authoring tool: join live data on
  the asset tag and keep the GlobalId as an attribute.
* A twin whose AIM is not updated after changes drifts from the building, and users stop
  trusting it: name who updates it at each trigger event.
* Write-back to the BMS without limits, audit logs and the BMS contractor's agreement can
  upset plant control: start read-only.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
