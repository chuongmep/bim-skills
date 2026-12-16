---
name: digital-twin-architecture
description: Designs digital twins of buildings and infrastructure that serve real use cases - starting from use cases and value, maturity levels, the reference architecture (data sources, integration, semantic model, storage, analytics, visualisation, actions), choosing platforms (Autodesk Tandem, Bentley iTwin, Azure Digital Twins with DTDL, AWS IoT TwinMaker, open-source stacks), BIM as the spatial backbone, data ownership, security and governance, and a phased roadmap. Use when the user plans, scopes or reviews a digital twin, compares twin platforms, or writes a twin architecture or roadmap. Not for sensor connectivity details (iot-integration) or the semantic model itself (brick-haystack).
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

Compare against the use cases: supported data sources and protocols, semantic model
(Brick/DTDL/own), BIM/IFC import, analytics, APIs and export (avoid lock-in), security
certifications, hosting region, licence model and total cost. Run a proof of concept on
one building with real data before a portfolio decision.

## 5. Governance and security

* Data ownership and access per data set; who may change setpoints from the twin.
* OT security: segregate building networks, no direct internet exposure of BMS,
  follow IEC 62443 practices, least privilege for integrations.
* Personal data (occupancy, badges) under privacy law: aggregate, minimise, inform.
* Keep the AIM updated: changes in the building must reach the model, or the twin
  drifts from reality.

## 6. Roadmap

Phase 1: one building, one or two use cases, data foundation (asset register, semantic
model, data pipeline). Phase 2: more use cases and analytics. Phase 3: portfolio and
automation. Each phase has success measures from the use cases, reviewed before the next.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
