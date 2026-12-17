---
name: green-certification
description: "Manages green building certification with BIM data - choosing a rating system (LEED, EDGE, BREEAM, Green Mark, WELL), checking the current version and rules, a credit tracker with owners and evidence, which credits BIM can support (energy, daylight, water, materials and embodied carbon, quantities, views), collecting evidence from models and schedules, and preparing submissions. Use when the user plans or tracks a certification, asks which credits a model can support, builds a credit tracker, or prepares evidence for LEED, EDGE, BREEAM or similar systems. Not for running the simulations themselves (energy-modeling, daylight-solar, embodied-carbon)."
license: MIT
---

# Green building certification

## 1. Choose and confirm the system

| System | Owner | Current version and notes |
|---|---|---|
| LEED | USGBC / GBCI | **v5** (BD+C, ID+C, O+M; launched April 2025, reference guide November 2025): 110 points; Certified 40, Silver 50, Gold 60, Platinum 80, and Platinum also needs decarbonisation credit minimums (for example an embodied carbon reduction under MRc2). Prerequisites that need BIM data: EAp1 Operational Carbon Projection and Decarbonization Plan, EAp2 Minimum Energy Efficiency (ASHRAE 90.1-2019 with addendum cr, or 90.1-2022; 2022 only from 1 January 2028), MRp2 Quantify and Assess Embodied Carbon (A1-A3 of structure, enclosure and hardscape, top three hotspots). **v4/v4.1** commercial registration stays open until 30 June 2027 (extended in June 2026); USGBC recommends v5 |
| BREEAM | BRE | **New Construction V7** (UK and International) opened for registration on 30 September 2025; older New Construction versions closed to new registrations on 27 January 2026. V7.1 has been released (its scope and dates by region: check breeam.com) |
| EDGE | IFC (World Bank Group), certified by approved bodies | At least 20 % predicted savings in energy, water and materials against a local baseline, in the EDGE app; since version 3 the materials indicator is embodied carbon. EDGE v4 was presented in August 2026: check which version the project registers under (go-live date unverified) |
| Green Mark, WELL, national systems | Their own bodies | Choose by market, client and investor requirements; read the current version's criteria before planning |

Last verified: 2026-12-17 (LEEDuser credit pages for LEED v5 NC; CaGBC and NRCA on the v4/v4.1
extension; BRE and breeam.com V7 FAQ; EDGE v4 webinar page). The Platinum decarbonisation
minimums are from secondary summaries: read them in the guide. This skill is the one home
for rating-system versions; other skills point here.

## 2. Credit tracker

One table for the project, kept in the CDE (starter CSV:
[assets/credit-tracker.csv](assets/credit-tracker.csv)):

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

Add the properties the evidence needs to the families or types **early**, in one
project property set (not a `Pset_` name, which is reserved for buildingSMART sets), for
example `CPset_Sustainability` with `EPDReference`, `RecycledContent`, `FlowRate`. Require
them with an IDS so evidence comes from schedules, not hand counts:

```xml
<specification name="EPD reference on wall and slab types" ifcVersion="IFC4">
  <applicability><entity><name><simpleValue>IFCWALLTYPE</simpleValue></name></entity></applicability>
  <requirements>
    <property dataType="IFCLABEL"><propertySet><simpleValue>CPset_Sustainability</simpleValue></propertySet>
      <baseName><simpleValue>EPDReference</simpleValue></baseName></property>
  </requirements>
</specification>
```

Write and run IDS files with `ids-authoring` and `ids-validation`. Credit areas mapped to
BIM data, with EDGE specifics: [references/credit-data-map.md](references/credit-data-map.md).
The tracker template has example rows for LEED v5, LEED v4.1 and EDGE; replace them with
the credits of the version the project registers under.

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

## Pitfalls

* Rating systems change versions, thresholds and accepted tools (LEED v4.1 and v5, EDGE
  v3 and v4): read the reference guide and registration terms of the version the project
  registers under before planning credits, and mark anything from memory or an older
  version as *Unverified*.
* EDGE scores materials in the EDGE app with its own library: a carbon calculation from
  another tool supports design choices but is not the credit evidence.
* EPDs and product data expire: one valid at design review may be out of date at
  construction review, so check validity against the submission date.
* Credit data typed into schedules by hand cannot be traced to a model revision: put the
  properties on types early and require them with IDS, as in section 3.
