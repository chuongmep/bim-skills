# ISO 19650 parts overview

Summaries in our own words. Buy the standards from ISO, BSI or your national body for
the authoritative text.

Last verified: 2026-12-17.

**Revision in progress:** ISO/DIS 19650-1 and ISO/DIS 19650-2 (prEN ISO 19650-2) are both
at "decision for a new DIS ballot" (stage 40.93, August 2026), so the first DIS did not
pass. The revision merges the delivery (part 2) and operational (part 3) processes into
one whole-life process in part 2; part 3 becomes an implementation guideline. The editions
below stay current until the new ones are published (2027 at the earliest, unverified).

Watch list for the revision (check the ISO catalogue before relying on any of these):

* second DIS ballot for parts 1 and 2;
* merge of parts 2 and 3;
* **reported, unverified:** a secondary source says the draft renames the BEP (to
  "information production plan") and regroups the process into nine steps. If a user
  mentions these terms, explain they come from a draft, not from a published standard.

Full title prefix for all parts: *Organization and digitization of information about
buildings and civil engineering works, including building information modelling (BIM)
-- Information management using building information modelling*.

## Part 1:2018 Concepts and principles

* Defines the vocabulary used by the other parts: information container, information
  model, appointing party, lead appointed party, appointed party, delivery team, task
  team, level of information need.
* Information requirement hierarchy (clause 5):
  * **OIR** organizational information requirements: what the organization needs to
    run its business and its asset portfolio.
  * **AIR** asset information requirements: what is needed to operate and maintain the
    asset; satisfied by the **AIM** (asset information model).
  * **PIR** project information requirements: what the appointing party needs to make
    decisions during the project (key decision points).
  * **EIR** exchange information requirements: what each appointment must deliver, when
    and how; derived from AIR and PIR. The appointed parties' answer accumulates in the
    **PIM** (project information model), which feeds the AIM at handover.
* Level of information need (clause 11): information is defined by purpose, with
  geometry, alphanumeric information and documentation each specified only to the level
  needed. The detailed framework is EN ISO 7817-1 (successor to EN 17412-1).
* Common data environment (clause 12): states WIP, Shared, Published, Archived and the
  transitions between them. See [process-and-cde.md](process-and-cde.md).
* Information delivery cycle and the perspectives of information (clause numbers
  unverified; check the ISO 19650-1 table of contents before citing).

## Part 2:2018 Delivery phase of assets

Defines the information management process for each appointment during design and
construction. Clause 5 has eight activities (5.1 to 5.8), detailed in
[process-and-cde.md](process-and-cde.md). Key outputs: EIR, BEP (pre- and post-appointment),
responsibility matrix, MIDP, TIDP, mobilization plan, risk register, information
protocol, PIM.

## Part 3:2020 Operational phase of assets

Information management while the asset is in use. The process starts from the AIR and
is driven by **trigger events** (planned events such as maintenance, unplanned events
such as failures, and appointment-related events). Maintains the AIM over the life of the
asset. Activities mirror part 2 but are oriented around trigger events and appointments
in operation.

## Part 4:2022 Information exchange

Criteria for exchanging information containers: what the receiving party checks before
accepting (conformance with the information standard and production methods, fitness
for the stated purpose, completeness, and that it is coordinated). Use it to define the
checks between CDE states and at each information exchange.

## Part 5:2020 Security-minded approach

Process for identifying sensitive information about a built asset and managing it:
sensitivity assessment, security triage, security strategy, security management plan,
security breach/incident management plan, and contractual security requirements. Apply
it before sharing any model of critical infrastructure, government buildings or
anything with security implications.

## Part 6:2025 Health and safety information

Published January 2025 (Edition 1); replaces PAS 1192-6:2018 as the main reference.
Concepts and principles for identifying, structuring, exchanging and reusing health and
safety risk information through the information management process; the principles
also apply where BIM is not used.

## Related standards

| Standard | Topic |
|---|---|
| EN ISO 7817-1 | Level of information need: concepts and principles |
| ISO 16739-1 | IFC data schema |
| ISO 21597 | Information container for linked document delivery (ICDD) |
| ISO 29481 | Information delivery manual (IDM) |
| ISO 23387 / ISO 12006 | Data templates / classification framework |
| BS 1192:2007+A2:2016, PAS 1192-2/3 | UK predecessors, withdrawn and replaced by ISO 19650 |
