---
name: green-certification
description: "Manages green building certification with BIM data - choosing a rating system (LEED, EDGE, BREEAM, Green Mark, WELL), checking the current version and rules, a credit tracker with owners and evidence, which credits BIM can support (energy, daylight, water, materials and embodied carbon, quantities, views), collecting evidence from models and schedules, and preparing submissions. Use when the user plans or tracks a certification, asks which credits a model can support, builds a credit tracker, or prepares evidence for LEED, EDGE, BREEAM or similar systems. Not for running the simulations themselves (energy-modeling, daylight-solar, embodied-carbon)."
license: MIT
---

# Green building certification

## 1. Choose and confirm the system

| System | Owner | Notes |
|---|---|---|
| LEED | USGBC / GBCI | LEED v5 launched in April 2025 (embodied carbon becomes a prerequisite); v4.1 is still used by projects registered under it. Check which version the project can still register under |
| EDGE | IFC (World Bank Group), certified by approved bodies | At least 20 % predicted savings in energy, water and materials against a local baseline, in the EDGE app; since version 3 the materials indicator is embodied carbon. EDGE v4 was presented in August 2026: check which version the project registers under (go-live date unverified) |
| BREEAM, Green Mark, WELL, national systems | Their own bodies | Choose by market, client and investor requirements |

Last verified: 2026-12 (EDGE v4 webinar page on edgebuildings.com). This skill is the one
home for rating-system versions; other skills point here.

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
