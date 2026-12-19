---
name: eir-air-oir
description: "Writes and reviews ISO 19650 information requirements for an appointing party - organizational (OIR), asset (AIR), project (PIR) and exchange information requirements (EIR) - and explains how they cascade into the AIM and PIM. Provides fill-in templates, owns the rule for choosing the IFC exchange version, and turns requirements into measurable checks (LOIN tables, IDS specifications) with a script that checks the requirements CSV is measurable. Use when the user is a client, owner or information manager asking to define BIM requirements, write an EIR or employer's information requirements, an AIR for facility management, OIR, PIR, client BIM brief, or to review whether requirements are complete and testable. Not for the BEP response (see bep-builder), the MIDP/TIDP delivery plans (see midp-tidp), LOD/LOIN matrices (see lod-loin-guide) or collecting asset register data (see fm-asset-data, cobie-handover)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Information requirements: OIR, AIR, PIR, EIR

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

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
   Give every attribute its own ID (`AIR-01.03`, not one `AIR-01` for a whole asset
   group) with unit or allowed values, so IDS rules and the compliance matrix can point
   at one line. Ask the system owner which fields the CAFM/CMMS actually imports, and
   name the update trigger in operation (ISO 19650-3 trigger events).
4. **PIR**: per project stage / key decision point, list the questions and the evidence
   needed (cost plan, area schedule, energy performance, compliance report).
5. **EIR**: assemble the template sections; express information needs as **level of
   information need** per stage and element group (EN ISO 7817-1: geometry with its five
   characteristics detail, dimensionality, location, appearance and parametric behaviour;
   alphanumeric information; documentation). Each row needs a purpose, milestone, actor
   and object or it is not testable (see `lod-loin-guide`). Wherever possible attach an IDS file so the requirement
   is machine-checkable (see the `ids-authoring` skill in the `data` plugin).
6. **Acceptance criteria**: state how each delivery is checked (IDS pass rate, clash
   count, naming compliance, CDE status) and who accepts it.
7. **Export the checks.** Write sections 1.2 and 1.3 of the EIR also as a CSV with one row
   per requirement: `requirement_id,stage,element_group,spec,threshold,check_method,accepted_by`
   (`spec` is the IDS file or rule name, `threshold` the pass level, e.g. `100 %` or
   `<= 25 mm`). `bep-builder` imports it as Appendix A (compliance matrix) and
   `ids-authoring` writes one IDS specification per row that names an IDS file. Check
   the CSV before handing it on:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/eir-air-oir/scripts/eir_req_check.py eir-requirements.csv            # table; exit 1 on gaps
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/eir-air-oir/scripts/eir_req_check.py eir-requirements.csv --format issues --spec-root ids/
   ```

   [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/eir-air-oir/scripts/eir_req_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/eir-air-oir/scripts/eir_req_check.py) flags missing or duplicate IDs,
   empty stage / element group / spec / method / acceptor, thresholds that are not a
   number with a unit (`minimal clashes`), unknown check methods, and IDS checks whose
   `.ids` file is not named or not found (`project.ids / spec "Walls stage 3"` is fine).
   Thresholds that start with an optional limit, comparator or tolerance sign, a number
   and a unit pass: `100 % of applicable specifications pass`, `0 open critical clashes`,
   `<= 25 mm`, `+/- 25 mm`, `>= 2 hours`, `<= 15 kWh/m2/yr`. `minimal clashes`,
   `5 approximately`, a bare `25` and `90 % where possible` fail.
8. **Before issuing**: run the ISO 19650-5 security triage. If a security management plan
   is needed, the EIR states access restrictions per container. List the information
   protocol items (licences and permitted use, liability for reliance, confidentiality,
   IP); they belong in the appointment, so ask for legal input.

## Choosing the IFC exchange version

This is the one home of the rule; `bep-builder` and `/management:bep` point here.

* **Buildings:** IFC 4 ADD2 TC1 with the Reference View where the task teams' exporters
  are certified or tested for it.
* **Infrastructure** (roads, rail, bridges, ports, alignments): IFC 4.3 ADD2
  (ISO 16739-1:2024), the first version with those entities.
* **Buildings on IFC 4.3:** only once every task team's exporter has been tested against
  the project IDS; buildingSMART defines no classic Reference View certification for
  IFC 4.3 that we could find (no certified exporters found, checked 2026-12-17,
  unverified), so name the exchange requirement or IDS instead of an MVD.
* Always attach the IDS and state the version per exchange; "IFC" alone cannot be checked.

## Reviewing requirements: quality checklist

| Check | Bad example | Good example |
|---|---|---|
| Purpose stated | "Provide a LOD 400 model" | "Provide door data so FM can plan maintenance: see AIR-DOOR-01" |
| Measurable | "Model must be accurate" | "Element location tolerance +/- 25 mm relative to survey grid" |
| Owner and timing | "Provide COBie" | "COBie (Facility, Floor, Space, Type, Component) at the handover milestone, S7 then A<n>" |
| Format and version | "IFC" | "IFC 4 ADD2 TC1 Reference View, checked against project.ids" (see Choosing the IFC exchange version) |
| No solution lock-in without reason | "Use software X" | "Native files compatible with X version N or later (reason: client CAFM import)" |
| Traceable | requirement with no ID | every requirement has an ID that the BEP compliance matrix can reference |

Report reviews as a table: requirement ID, problem, severity, suggested rewrite.

## Limits

* Writes and checks requirements; it cannot decide which attributes the client's
  CAFM/CMMS really imports or which decisions the client really takes. Confirm field by
  field with the system owner and the client.
* Pset mappings in the AIR template are suggestions per IFC 4; check them against the
  schema version chosen for the exchange.
* Does not draft legal clauses (information protocol, licences, liability); it lists
  what the appointment must cover.
* `eir_req_check.py` checks form (IDs, required fields, thresholds, methods, files), not
  whether a threshold is sensible or a requirement is needed.

## Pitfalls

* "LOD 300/400" alone is ambiguous: state the level of information need per element
  group and stage (see `lod-loin-guide`).
* A generic EIR copied with BIM uses nobody needs inflates every bid; drop each
  requirement that no decision or activity uses (workflow step 1).
* One EIR for the whole project: an EIR is per appointment, so the lead appointed party
  writes its own for each appointed party.
* Leaving out the ISO 19650-5 sensitivity assessment outcome, or the coordinate system,
  origin and units: the first exposes sensitive assets, the second breaks federation.

## Related skills

`bep-builder` (the response to the EIR), `midp-tidp` (delivery planning),
`naming-convention`, `uniclass-omniclass`, `iso-19650`.
