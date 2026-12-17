---
name: digital-strategy
description: "Writes a digital and BIM strategy for an AEC firm - current-state maturity assessment with defined levels 1-5 per area, vision and goals tied to business outcomes, a capability roadmap across people, process, technology and data sequenced by dependency and change load, the openBIM-or-platform stance, governance and decision rights, standards, training, budget and KPIs, and change management, including tying goals to national BIM mandates. Use when the user prepares or reviews a firm-wide digital or BIM strategy, assesses digital maturity, plans a multi-year roadmap or sets digital KPIs. Not for a single project's BIM execution plan (bep-builder), ISO 19650 process detail (iso-19650) or the case for one pilot (innovation-proposal)."
license: MIT
---

# Digital strategy

## 1. Current state

Assess each area 1-5 with evidence (interviews, project samples, tool and licence data),
not opinion alone. Score against the level descriptions in
[references/maturity-levels.md](references/maturity-levels.md) so two assessors give the
same score.

| Area | Look at |
|---|---|
| People | Roles, skills by discipline, BIM/digital staff, training records |
| Process | Standards in use, ISO 19650 alignment, QA, how projects start and close |
| Technology | Authoring tools, CDE, versions, hardware, licences, integrations |
| Data | Templates, libraries, classification, reuse of project data, reporting |
| Delivery | Share of projects delivered to the firm standard, client requirements met |
| Leadership | Sponsor, budget, decision process, link to business plan |

Score on a sample of at least 3-5 live projects per office (a default), chosen by the
assessor, not by the office. Output: a heat map per area and office or discipline, with
the 5-10 biggest gaps.

## 2. Vision and goals

Where a government or client mandates BIM (national roadmaps, public-client
requirements), tie goals and roadmap dates to its milestones; check the current official
text.

Link every goal to a business outcome the board already tracks: margin, win rate,
rework, programme certainty, client retention, staff retention, carbon. Example form:
"By [date], [measurable change] on [scope], so that [business outcome]." Keep 3-6 goals.

## 3. Capability roadmap

| Horizon | People | Process | Technology | Data |
|---|---|---|---|---|
| 0-12 months | Core skills, champions | Firm standard, templates | Consolidate tools, CDE | Naming, classification |
| 1-2 years | Role paths, advanced skills | Automated QA, lessons learned | Integrations, automation | Firm-wide dashboards |
| 2-3 years | New roles (data, automation) | Data-driven delivery | Platform choices reviewed | Reuse across projects |

Each item has an owner, cost, dependency and the goal it serves. Fill the table from
the gaps, not from a vendor list; new technology enters through `tech-radar-aec`.

Sequencing rules:

* **Dependencies first.** Naming, classification and templates (data) before dashboards;
  dashboards before automation; clean structured data before AI. An AI item whose input
  data scores below 3 waits.
* **Change load.** A team absorbs one or two major tool or process changes a year; phase
  the roadmap by change load per team, not only by budget.
* **Platform stance, decided early and recorded.** openBIM exchange (IFC, BCF, IDS) as
  the contract format, or one vendor's cloud platform as the backbone, or a mix with a
  stated boundary. It drives lock-in, exit cost and which tools enter the radar.

## 4. Governance, standards and training

* Steering group (sponsor, operations, IT, discipline leads) meets quarterly; a
  digital/BIM lead owns delivery.
* Decision rights: who approves new tools, standards changes and spend.
* One firm standard (templates, naming, BEP template) with versioning; projects may
  deviate only with recorded approval. See `iso-19650`, `bep-builder`, `naming-convention`.
* Data and AI policy: data classes and permitted tools (`ai-security`); which AI use
  cases to pursue (`ai-in-aec`).
* Training: state the capabilities each role needs and the budget; the curriculum and
  assessment are built with `training-program`.

## 5. Budget and KPIs

* Budget per year by category: licences, hardware, training, staff, consultants,
  development. State assumptions; check current vendor pricing.
* KPIs: leading (training completion, projects on standard, adoption of tools) and
  lagging (rework hours, RFIs from coordination errors, delivery on time, margin).
  Set baseline and target; report quarterly, for example in `powerbi-bim`. Keep them in
  [assets/kpi-register.csv](assets/kpi-register.csv) (goal, leading or lagging,
  definition, baseline, target, source, owner, frequency).

## 6. Change management

* Explain why, in business terms, before what and how.
* Roll out each new tool or standard with `technology-adoption` (pilot, champions,
  support, retiring the old way).
* Collect feedback each quarter and adjust the roadmap; record changes and reasons.

## 7. The document

Outline (about 10-15 pages plus appendices): 1 summary and decisions asked for; 2 where
we are (heat map, top gaps); 3 vision and 3-6 goals; 4 platform stance; 5 roadmap by
horizon; 6 governance and decision rights; 7 people and training; 8 budget; 9 KPIs with
baselines; 10 risks and change plan. Example goal: "By 2028-12, 80% of new projects
pass the firm model check at every milestone, so that coordination rework hours fall by
a quarter." Produce it with `document-writer` and the board summary with
`presentation-deck`.

## Limits

* No cost benchmarks (such as IT spend as a share of revenue): use the firm's own
  figures and vendor quotes.
* Does not replace a check of the BIM mandates and public-client rules in each
  jurisdiction where the firm works.
* Maturity scores compare the firm with itself over time, not with other firms.

## Pitfalls

* **Scores without evidence.** A maturity score from opinion differs per assessor;
  score against [references/maturity-levels.md](references/maturity-levels.md).
* **Goals that are activities.** "Roll out a CDE" is a roadmap item, not a goal.
* **AI before data.** Automation and AI on unstructured data fail; follow the
  dependency order in section 3.
* **Targets before baselines, lagging KPIs only.** Measure the baseline first and pair
  each lagging KPI with a leading one.
* **Mandate dates from memory.** Check the current official text before fixing roadmap
  dates to them.
