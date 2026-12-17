---
name: bep-builder
description: "Drafts and reviews BIM Execution Plans (BEP) in line with ISO 19650-2 - the pre-appointment BEP submitted with a tender and the post-appointment BEP confirmed at appointment - by interviewing the user and filling structured templates (information management roles, delivery strategy, federation strategy, responsibility matrix, information standard, production methods, software and IT, CDE, LOIN, milestones). Use when the user asks to write, review, update or check a BEP, BIM execution plan, BIM plan, project execution plan for BIM, or to respond to an EIR. Not for writing the client's EIR (see eir-air-oir), the MIDP/TIDP register (see midp-tidp) or LOD/LOIN matrices (see lod-loin-guide)."
license: MIT
---

# BEP builder

A BEP is the delivery team's answer to the appointing party's EIR. Under ISO 19650-2 there
are two versions:

| Version | Clause | When | Purpose |
|---|---|---|---|
| Pre-appointment BEP | 5.3.2 | Tender response | Shows how the prospective delivery team would meet the EIR; used to evaluate the bid |
| Post-appointment (delivery team's) BEP | 5.4.1 | After appointment, before mobilization | Confirms and details the approach; becomes part of the appointment |

Templates: [assets/bep-pre-appointment.md](assets/bep-pre-appointment.md),
[assets/bep-post-appointment.md](assets/bep-post-appointment.md).

## Workflow: drafting a BEP

1. **Collect inputs.** Ask for (or read, if files are provided) the EIR, the project
   information standard, production methods and procedures, information protocol,
   programme and the list of task teams. Without an EIR, say so and draft against
   stated assumptions, listed in an "Assumptions" section.
2. **Interview, one topic at a time.** Use the question bank below. Accept "unknown" and
   mark the field `TBC` rather than inventing.
3. **Fill the template.** Copy the right template and replace every `{{placeholder}}`.
   Keep the template's section numbers so reviewers can compare BEPs.
4. **Cross-check against the EIR.** Build an EIR-to-BEP compliance table (EIR clause, BEP
   section, compliant / partially / not, comment). Every EIR requirement must appear.
   Then, as lead appointed party, build the detailed responsibility matrix (ISO 19650-2
   5.4.2, template Appendix B) and issue an EIR to each appointed party (5.4.3) derived
   from the BEP and that matrix. Write those second-tier EIRs with `eir-air-oir`.
5. **Flag risks.** Anything not achievable (software, capacity, timing) goes to the
   information delivery risk register section with an owner and mitigation.
6. **Deliver** as Markdown (or a doc/docx if the user asks) and list the `TBC` items.

## Question bank

* Project: name, code, location, appointing party, lead appointed party, contract form, stages.
* People: information manager(s), task team leaders, contact details, authorities.
* Goals and uses: which BIM uses (design coordination, clash detection, quantity take-off,
  4D, 5D, FM handover, COBie, digital twin)? Link each to a PIR/AIR.
* Information standard: naming convention (fields and codes), classification system
  (Uniclass 2015, OmniClass, national), units, coordinates and origin, LOIN definitions.
* Federation strategy: how models are split (by discipline, zone, level), who owns which
  volume/system code, federation frequency, coordination tool.
* Production methods: modelling guidelines, clash detection process and tolerances, model
  checking (IDS, rules), drawing production from models, quality checks before Shared.
* Exchange: formats (native, IFC 4.3 ADD2 with the exchange requirement or IDS file, IFC 4
  ADD2 TC1 Reference View, BCF, COBie, PDF), exchange frequency, CDE platform and workflow
  states, status codes.
* Software and hardware: products and versions per task team, interoperability tests.
* Programme: information delivery milestones, links to MIDP/TIDP.
* Security: sensitivity assessment outcome (ISO 19650-5), access rules.

## Reviewing an existing BEP

Score each template section 0-2 (missing, partial, complete) and check:

* Every EIR requirement is answered (compliance table).
* Roles are named people, not only companies.
* Federation strategy and volume codes match the naming convention.
* Clash tolerances, model checking rules and acceptance criteria are measurable.
* IFC version, MVD or exchange requirement (IDS) and exchange frequency are stated.
* The lead appointed party's EIR to each appointed party (5.4.3) exists.
* The responsibility matrix covers every deliverable in the MIDP.

Report results as a table plus a prioritised list of fixes.

## Pitfalls

* Writing "IFC 4.3 Reference View": buildingSMART has published no classic MVD for IFC 4.3.
  Name the exchange requirement or the IDS file instead.
* Filling the post-appointment BEP like the tender version: after appointment (5.4.1) it
  must name people, confirm the detailed responsibility matrix and turn every proposal
  ("we would") into a commitment.
* Stopping at the BEP: the lead appointed party still owes each appointed party its own
  EIR (5.4.3); without it the requirements never reach the task teams.
* Volume/system codes in the federation strategy that differ from the naming
  convention's code list: every container name then fails validation.
* Qualitative acceptance criteria ("minimal clashes", "accurate model"): give tolerances
  in mm, clash counts by priority and IDS pass rates, or nobody can accept a delivery.

## Related skills

`eir-air-oir` (what the BEP answers), `midp-tidp` (delivery plans the BEP references),
`naming-convention` (container IDs), `iso-19650` (process background).
