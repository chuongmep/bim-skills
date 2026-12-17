---
name: eir-air-oir
description: "Writes and reviews ISO 19650 information requirements for an appointing party - organizational (OIR), asset (AIR), project (PIR) and exchange information requirements (EIR) - and explains how they cascade into the AIM and PIM. Provides fill-in templates and turns requirements into measurable checks (LOIN tables, IDS specifications). Use when the user is a client, owner or information manager asking to define BIM requirements, write an EIR or employer's information requirements, an AIR for facility management, OIR, PIR, client BIM brief, or to review whether requirements are complete and testable. Not for the BEP response (see bep-builder), LOD/LOIN matrices (see lod-loin-guide) or collecting asset register data (see fm-asset-data, cobie-handover)."
license: MIT
---

# Information requirements: OIR, AIR, PIR, EIR

## How they relate (ISO 19650-1, clause 5)

```
OIR  organizational information requirements   (why the organization needs information)
 |-- AIR  asset information requirements        -> satisfied by the AIM (asset information model)
 |-- PIR  project information requirements      -> key decisions during the project
        \
         EIR  exchange information requirements  (per appointment: what, when, how, to what level)
                -> answered by the BEP, delivered through the MIDP/TIDP into the PIM
                -> the PIM feeds the AIM at handover
```

* OIR lives at organization level and outlasts any project. AIR is set per asset or
  portfolio and is often refined per project (ISO 19650-3).
* PIR is project specific: the questions the client must answer at each decision point.
* An EIR is written **per appointment** (client to lead appointed party, and again from a
  lead appointed party to each of its appointed parties). It combines the relevant AIR
  and PIR with the commercial, management and technical rules for that appointment.

Templates: [assets/oir-template.md](assets/oir-template.md),
[assets/air-template.md](assets/air-template.md),
[assets/pir-template.md](assets/pir-template.md),
[assets/eir-template.md](assets/eir-template.md).

## Workflow: writing requirements

1. **Start from purposes, not from BIM.** For each requirement ask "which decision or
   activity uses this information?" If nobody uses it, drop it.
2. **OIR**: list business functions (strategic planning, asset management, finance,
   compliance, H&S) and the information each needs.
3. **AIR**: per asset type, list the attributes operations needs (identity, location,
   classification, manufacturer, warranty, maintenance, spares, condition), the source
   (design, construction, commissioning) and the target system (CAFM/CMMS, GIS, ERP).
4. **PIR**: per project stage / key decision point, list the questions and the evidence
   needed (cost plan, area schedule, energy performance, compliance report).
5. **EIR**: assemble the template sections; express information needs as **level of
   information need** per stage and element group (EN ISO 7817-1: geometry,
   alphanumeric, documentation). Wherever possible attach an IDS file so the requirement
   is machine-checkable (see the `ids-authoring` skill in the `data` plugin).
6. **Acceptance criteria**: state how each delivery is checked (IDS pass rate, clash
   count, naming compliance, CDE status) and who accepts it.
7. **Export the checks.** Write sections 1.2 and 1.3 of the EIR also as a CSV with one row
   per requirement: `requirement_id,stage,element_group,spec,threshold,check_method,accepted_by`
   (`spec` is the IDS file or rule name, `threshold` the pass level, e.g. `100 %` or
   `<= 25 mm`). `bep-builder` imports it as Appendix A (compliance matrix) and
   `ids-authoring` writes one IDS specification per row that names an IDS file.

## Reviewing requirements: quality checklist

| Check | Bad example | Good example |
|---|---|---|
| Purpose stated | "Provide a LOD 400 model" | "Provide door data so FM can plan maintenance: see AIR-DOOR-01" |
| Measurable | "Model must be accurate" | "Element location tolerance +/- 25 mm relative to survey grid" |
| Owner and timing | "Provide COBie" | "COBie (Facility, Floor, Space, Type, Component) at stage 6 handover, S7 then A6" |
| Format and version | "IFC" | "IFC 4 ADD2 TC1, Reference View; IFC 4.3 for infrastructure" |
| No solution lock-in without reason | "Use software X" | "Native files compatible with X version N or later (reason: client CAFM import)" |
| Traceable | requirement with no ID | every requirement has an ID that the BEP compliance matrix can reference |

Report reviews as a table: requirement ID, problem, severity, suggested rewrite.

## Pitfalls

* "LOD 300/400" alone is ambiguous: state the level of information need per element
  group and stage (see `lod-loin-guide`).
* A generic EIR copied with BIM uses nobody needs inflates every bid; drop each
  requirement that no decision or activity uses (workflow step 1).
* One EIR for the whole project: an EIR is per appointment, so the lead appointed party
  writes its own for each appointed party.
* "Provide IFC" with no version, view or IDS: the delivery cannot be checked; name the
  schema version and attach the IDS.
* Leaving out the ISO 19650-5 sensitivity assessment outcome, or the coordinate system,
  origin and units: the first exposes sensitive assets, the second breaks federation.

## Related skills

`bep-builder` (the response to the EIR), `midp-tidp` (delivery planning),
`naming-convention`, `uniclass-omniclass`, `iso-19650`.
