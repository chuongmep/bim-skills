---
name: green-certification
description: Manages green building certification with BIM data - choosing a rating system (LEED, EDGE, LOTUS in Vietnam, BREEAM, Green Mark, WELL), checking the current version and rules, a credit tracker with owners and evidence, which credits BIM can support (energy, daylight, water, materials and embodied carbon, quantities, views), collecting evidence from models and schedules, and preparing submissions. Use when the user plans or tracks a certification, asks which credits a model can support, builds a credit tracker, or prepares evidence for LEED, EDGE, LOTUS or similar systems. Not for running the simulations themselves (energy-modeling, daylight-solar, embodied-carbon).
---

# Green building certification

## 1. Choose and confirm the system

| System | Owner | Notes |
|---|---|---|
| LEED | USGBC / GBCI | Prerequisites and credits by category; versions change (check the current version and registration rules) |
| EDGE | IFC (World Bank Group), certified by approved bodies | Resource-efficiency targets for energy, water and embodied energy in materials, through the EDGE app |
| LOTUS | Vietnam Green Building Council (VGBC) | Vietnamese system for several building types |
| BREEAM, Green Mark, WELL, others | Their own bodies | Choose by market, client and investor requirements |

Rating systems change their versions, thresholds and accepted tools. **Read the current
reference guide and the project's registration terms before planning credits**, and mark
anything taken from memory or an older version as *Unverified*.

## 2. Credit tracker

One table for the project, kept in the CDE:

| Credit | Points targeted | Status | Owner | Evidence | Source of data | Due |
|---|---|---|---|---|---|---|
| (from the rating system) | | Yes / Maybe / No | | Drawing, calc, report | Model, schedule, simulation | |

Review it at each design stage; move credits between Yes, Maybe and No with reasons.

## 3. Where BIM helps

| Credit area | BIM input |
|---|---|
| Energy performance | Analytical model and zones (`energy-modeling`) |
| Daylight and views | Geometry, glazing, room data (`daylight-solar`) |
| Materials, embodied carbon, LCA | Materials and quantities (`embodied-carbon`, `quantity-takeoff`) |
| Water use | Fixture schedules with flow rates from the model |
| Site and landscape | Areas of planting, permeable surfaces, parking from the site model |
| Indoor environment | Room schedules: areas, occupancy, ventilation rates |
| Regional and recycled content | Material properties (supplier, distance, recycled content) on types |

Add the properties the evidence needs (flow rate, recycled content, EPD reference) to the
families or types **early**, and check them with IDS (coordination plugin), so evidence
comes from schedules, not from hand counts.

## 4. Evidence

* Each credit gets a folder with the required forms, calculations, drawings and
  product data, named by credit code.
* Schedules exported from the model carry the model revision and date.
* Simulations state the method, tool and version accepted by the rating system.
* Keep supplier documents (EPDs, product data sheets) with their validity dates.

## 5. Submission and review

Submit by the system's stages (design review, construction review); answer reviewer
comments with traceable changes (which model or calculation changed). Keep the tracker
and evidence after certification for audits and operation.
