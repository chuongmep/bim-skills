---
name: digital-twin-architecture
description: "Designs digital twins of buildings and infrastructure that serve real use cases - use cases and value first, latency tiers and data sizing, the reference architecture (sources, integration, semantic model, storage, analytics, visualisation, actions), choosing platforms with a weighted matrix and a scoring script with must-criteria and a sensitivity check, a proof of concept with an exit test (Autodesk Tandem, Bentley iTwin, Azure Digital Twins with DTDL and RealEstateCore, AWS IoT TwinMaker, open-source stacks), ISO/IEC 30173 terms and ISO 19650-3 for the operational phase, BIM as the spatial backbone, data ownership, OT security and governance, and a phased roadmap. Use when the user plans, scopes or reviews a digital twin, compares or scores twin platforms, or writes a twin architecture or roadmap. Not for sensor connectivity details (see iot-integration) or the semantic model itself (see brick-haystack)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Digital twin architecture

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Use cases first

A twin is justified by decisions it improves. Write 3-5 use cases with owner, decision,
data and value (energy setpoints: kWh saved; space consolidation: m² released;
condition-based maintenance of critical plant: downtime avoided; comfort complaints:
fewer tickets). Start with one or two that have data today and an owner who will act.

**A twin does not fix data quality.** If the asset register and point mapping are under
about 90 % complete (`fm-asset-data`, `iot-integration`), phase 1 is data, not a platform.

Name the target maturity honestly: descriptive (model and live data in context) is the
usual first step; diagnostic, predictive and prescriptive need history, analytics and
users who trust the outputs.

## 2. Latency and size

* **Latency per use case:** dashboards tolerate minutes; fault detection runs on 5-15 min
  data; control write-back needs seconds and a local fallback. A cloud twin is never in
  a life-safety control loop.
* **Data volume:** points × sample rate × retention. 10 000 points at 1 min is about
  5 billion readings a year. Per-point or per-tag licence pricing often dominates the
  5-year cost: price the full point count, not the PoC.

## 3. Reference architecture

| Layer | Content | Examples |
|---|---|---|
| Sources | BIM/AIM, BMS, IoT sensors, meters, CMMS, booking, ERP | IFC, BACnet, Modbus, MQTT, APIs |
| Integration | Connectors, gateways, ETL, event streams | IoT hubs, edge gateways |
| Semantic model | What each data point is and where | Brick, Haystack, DTDL, IFC |
| Storage | Timeseries, graph, documents, model | Time-series DB, graph DB, CDE |
| Analytics | Rules, KPIs, fault detection, ML | Python, platform analytics |
| Visualisation | 3D model with data, dashboards | Tandem, iTwin, web viewers, BI |
| Action | Work orders, alerts, setpoints | CMMS, BMS write-back (with safeguards) |

**BIM is the spatial backbone:** spaces, assets and systems with stable ids are the keys
that join all other data (join live data on the asset tag; see `fm-asset-data` on why
GlobalIds and Revit Tags are not enough).

**Semantic model master.** Azure Digital Twins models buildings with the RealEstateCore
DTDL ontology; Brick and REC concepts map to it, but relationships and validation
differ. Keep Brick (or REC) as the master (`brick-haystack`) and generate the platform's
model from it, so a platform change does not lose the semantics.

## 4. Choosing a platform

Agree weights with the owner before the demos, score 1-5 on the owner's data, and rule
out any platform that fails a must. The template is
[assets/platform-scoring.csv](assets/platform-scoring.csv) (one `<platform>_score` column
each); rank it with:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/digital-twin-architecture/scripts/twin_scoring.py scoring.csv --must-threshold 3 --swing 5
```

It checks weights add to 100 and scores are 1-5, rules out platforms below the threshold
on a must, ranks by weighted score and moves each weight by ±5 points: a leader that
changes means the matrix does not decide and the PoC must (exit code 1).

| Criterion | Weight (example) | What to check |
|---|---|---|
| Use-case fit | 25 % | Each use case shown with the owner's data, not a vendor demo |
| Data sources | 15 % | BACnet, Modbus, MQTT, meters, CMMS, booking connectors; edge gateway |
| Semantic model | 10 % | Brick, Haystack, DTDL or own; import and export |
| BIM / IFC | 10 % | IFC import (schema, size), GlobalId kept, updates without re-linking |
| Openness | 15 % | APIs, bulk export of data and model, open formats (exit plan) |
| Security and hosting | 10 % | ISO 27001, SOC 2, hosting region, SSO, OT access model |
| Cost | 15 % | Licence model (per m², per point, per user), integration effort, 5-year total |

**Product status changes fast** (last verified: 2026-12-17): AWS ended IoT Analytics
(December 2025) and IoT Events (May 2026). For AWS IoT TwinMaker no end-of-life notice
was found on the [AWS product lifecycle page](https://docs.aws.amazon.com/general/latest/gr/service-lifecycle.html):
its status is unverified, check before choosing it. No retirement of Azure Digital Twins
as a whole was announced (only of its preview APIs): check Azure Updates.

**Proof of concept** (one building, before a portfolio decision):

* 8-12 weeks, one or two use cases, a fixed data scope (named BMS points, meters, model).
* Success criteria written first: latency and completeness (for example 95 % of points
  live), the use-case result, effort to add a second building, and the users' verdict.
* **Exit test:** export the full semantic model and three months of timeseries in open
  formats (TTL or JSON, Parquet or CSV) and re-import them elsewhere. A platform that
  fails this is a lock-in risk, whatever its score.
* Review: go, change platform, or stop; keep the data and mappings either way.

## 5. Governance and security

* Data ownership and access per data set; who may change setpoints from the twin.
* OT security: segregated building networks, no direct internet exposure of the BMS,
  IEC 62443 practices, least privilege for integrations (`iot-integration` §6).
* Occupancy and badge data are personal data: aggregate, minimise, inform.
* ISO 19650-3 sets the information management process for the operational phase (AIR,
  AIM, trigger events): name who updates the AIM at each trigger event, or the twin drifts
  from the building and users stop trusting it.
* Use the terms of ISO/IEC 30173:2023 (digital twin concepts and terminology).

## 6. Roadmap

Phase 1: one building, one or two use cases, data foundation (asset register, semantic
model, pipeline). Phase 2: more use cases and analytics. Phase 3: portfolio and
automation. Each phase is reviewed against its use-case measures before the next.

## Limits

* Gives an architecture and a selection method, not vendor prices or feature lists:
  check every platform claim in the PoC with the owner's data.
* `twin_scoring.py` ranks what you scored; it cannot make the scores objective. The
  sensitivity check covers weights, not scoring errors.
* Sizing figures are orders of magnitude for planning, not a storage design.

## Pitfalls

* Choosing the platform before the use cases: a vendor demo on sample data proves nothing.
* Write-back to the BMS without limits, audit logs and the BMS contractor's agreement can
  upset plant control: start read-only.
* Pricing the PoC (500 points) instead of the portfolio (50 000 points).

## Resources

Repositories and samples: [references/resources.md](references/resources.md).
