---
name: green-certification
description: "Manages green building certification with BIM data - current versions and rules of LEED (v4.1, v5), BREEAM (New Construction V7), EDGE, Green Mark and WELL, prerequisites that need model data, a credit tracker (scorecard) with owners, evidence and dates plus a script that checks it against the target level, which credits BIM can support (energy, daylight, water, materials and embodied carbon, quantities), IDS rules for evidence properties, and preparing design and construction submissions. Use when the user plans or tracks a certification or precertification, asks which credits a model can support, builds or checks a credit tracker, or prepares evidence for LEED, BREEAM, EDGE or similar systems. Not for running the simulations or calculations themselves (energy-modeling, daylight-solar, embodied-carbon)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Green building certification

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Choose and confirm the system

| System | Owner | Current version and notes |
|---|---|---|
| LEED | USGBC / GBCI | **v5** (BD+C, ID+C, O+M; launched April 2025, reference guide November 2025): 110 points; Certified 40, Silver 50, Gold 60, Platinum 80, and Platinum also needs decarbonisation credit minimums (for example an embodied carbon reduction under MRc2). Prerequisites that need BIM data: EAp1 Operational Carbon Projection and Decarbonization Plan, EAp2 Minimum Energy Efficiency (ASHRAE 90.1-2019 with addendum cr, or 90.1-2022; 2022 only from 1 January 2028), MRp2 Quantify and Assess Embodied Carbon (A1-A3 of structure, enclosure and hardscape, top three hotspots). **v4/v4.1** commercial registration stays open until 30 June 2027 (extended in June 2026); USGBC recommends v5 |
| BREEAM | BRE | **New Construction V7** (UK and International) opened for registration on 30 September 2025; older New Construction versions closed to new registrations on 27 January 2026. **V7.1** is the registration version for all New Construction assessments since 26 August 2026; projects registered under V7.0 or earlier may upgrade free or stay. The largest changes are in Man 01 and Man 04 |
| EDGE | IFC (World Bank Group), certified by approved bodies | At least 20 % predicted savings in energy, water and materials against a local baseline, in the EDGE app; since version 3 the materials indicator is embodied carbon. EDGE v4 was presented in August 2026: check which version the project registers under (go-live date unverified) |
| Green Mark, WELL, national systems | Their own bodies | Choose by market, client and investor requirements; read the current version's criteria before planning |

Last verified: 2026-12-19 for BREEAM V7.1 (BRE news), 2026-12-17 for the rest (LEEDuser credit pages for LEED v5 NC; CaGBC and NRCA on the v4/v4.1
extension; BRE and breeam.com V7 FAQ; EDGE v4 webinar page). The Platinum decarbonisation
minimums are from secondary summaries: read them in the guide. This skill is the one home
for rating-system versions; other skills point here.

A credit is only as good as the version's reference guide plus the addenda in force at
registration: record the guide edition and addenda date in the tracker.

## 2. Credit tracker

One table for the project, kept in the CDE. Start from
[assets/credit-tracker.csv](assets/credit-tracker.csv) (example rows for LEED v5, LEED
v4.1 and EDGE; replace them with the credits of the version the project registers under).
Its columns: `system`, `version`, `guide_edition`, `credit_code`, `credit_name`,
`points_available` (`required` for a prerequisite), `points_targeted`, `status` (Yes /
Maybe / No), `review_phase` (design / construction), `owner`, `evidence`,
`evidence_path` (folder in the CDE), `data_source`, `bim_property`, `due`,
`last_checked`, `notes`.

Review it at each design stage; move credits between Yes, Maybe and No with reasons, and
decide at registration which credits go to the design review and which to the
construction review. Check it before every review meeting:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/green-certification/scripts/credit_tracker_check.py tracker.csv --target-level gold --evidence-dir ./evidence
```

It totals Yes and Maybe points per system and version, and flags prerequisites not at
Yes, Yes credits without owner, evidence or due date, overdue items, entries not checked
for 12 months, missing evidence folders, points targeted above the points available (only the
available points count) and a Yes total under the target (exit 1).

## 3. Where BIM helps

| Credit area | BIM input |
|---|---|
| Energy performance | Analytical model and zones (`energy-modeling`) |
| Daylight and views | Geometry, glazing, room data (`daylight-solar`) |
| Materials, embodied carbon, LCA | Materials and quantities (`embodied-carbon`, `quantity-takeoff`) |
| Water use | Fixture schedules with flow rates from the model |
| Site and landscape | Areas of planting, permeable surfaces, hardscape, parking from the site model |
| Indoor environment | Room schedules: areas, occupancy, ventilation rates |
| Regional and recycled content | Material properties (supplier, distance, recycled content) on types |

Add the properties the evidence needs to the families or types **early**, in one project
property set (not `Pset_`, which buildingSMART reserves), for example
`CPset_Sustainability` with `EPDReference`, `RecycledContent`, `FlowRate`, and require them
with an IDS so evidence comes from schedules, not hand counts. Starter IDS (IDS 1.0):
[assets/sustainability-properties.ids](assets/sustainability-properties.ids); write and
run IDS files with `ids-authoring` and `ids-validation`. Credit areas mapped to BIM data,
with EDGE specifics: [references/credit-data-map.md](references/credit-data-map.md).

## 4. Evidence

* Each credit gets a folder (the tracker's `evidence_path`) with the required forms,
  calculations, drawings and product data, named by credit code.
* Schedules exported from the model carry the model revision and date.
* Simulations state the method, tool and version accepted by the rating system.
* Keep supplier documents (EPDs, product data sheets) with their validity dates.

## 5. Submission and review

Submit by the system's stages (LEED design and construction reviews, precertification
where offered; BREEAM design-stage and post-construction assessments). In BREEAM a
licensed assessor owns the submission and the design team supplies dated evidence
traceable to the stage. Answer reviewer comments with traceable changes (which model or
calculation changed). Keep the tracker and evidence after certification for audits.

## Limits

* This skill does not score credits or replace the reference guide, the certification
  body's online tool (LEED Online, the EDGE app, BREEAM assessor tools) or the assessor.
* Thresholds, credit names and codes here are summaries of the versions named; the
  guide wins, and other LEED rating systems (ID+C, O+M) differ from BD+C.
* BIM gives quantities and properties; many credits (commissioning, waste, management,
  community, operations) have no model evidence.
* `credit_tracker_check.py` checks the tracker's bookkeeping, not whether a credit is
  achieved; Platinum credit minimums in LEED v5 are not checked.

## Pitfalls

* Rating systems change versions, thresholds and accepted tools: read the reference
  guide and registration terms of the version the project registers under before
  planning credits, and mark anything from memory or an older version as *Unverified*.
* EDGE scores materials in the EDGE app with its own library: a carbon calculation from
  another tool supports design choices but is not the credit evidence.
* EPDs and product data expire: one valid at design review may be out of date at
  construction review, so check validity against the submission date.
* Credit data typed into schedules by hand cannot be traced to a model revision.

## Evals

Output-quality test cases: [evals/evals.json](evals/evals.json).
