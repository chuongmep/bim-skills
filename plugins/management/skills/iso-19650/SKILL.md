---
name: iso-19650
description: "Explains and applies the ISO 19650 series (parts 1-6) for information management using BIM - the delivery and operational processes, roles (appointing party, lead appointed party, appointed party, task team), information requirements, common data environment (CDE) states WIP/Shared/Published/Archived and UK National Annex status codes. Use when the user asks about ISO 19650, BS EN ISO 19650, CDE workflow, information containers, suitability or status codes, project or asset information models (PIM/AIM), how to set up or audit a project for ISO 19650 (information management audit), the IMI Framework / UK BIM Framework guidance, or what happens when an information model is rejected. Not for setting up a CDE platform (see cde-administration), container names (see naming-convention) or issuing a transmittal (see transmittal)."
license: MIT
---

# ISO 19650 information management

Use this skill to answer questions about the ISO 19650 series and to turn it into
concrete project actions (who does what, which document, which CDE state).

## Ground rules

* The ISO text is copyrighted. Explain in your own words and cite clause numbers
  (for example "ISO 19650-2, 5.1.4"); never paste standard text.
* ISO 19650 is a process standard. It does not prescribe software, file formats,
  naming fields or status codes. Those come from a **national annex** (for example the
  UK National Annex to BS EN ISO 19650-2) or from the project's **information standard**.
  Always say which layer a rule comes from.
* National adoptions (BS EN ISO, DIN EN ISO, ...) may carry national annexes. Ask which
  adoption and annex the appointment names.
* If the user's contract or employer's documents set different rules, those win. Ask
  for them before advising on a live project.

## Quick map of the series

| Part | Scope | Use it for |
|---|---|---|
| 19650-1:2018 | Concepts and principles | Vocabulary, information requirements hierarchy, CDE concept |
| 19650-2:2018 | Delivery phase of assets | Appointments, BEP, MIDP/TIDP, the 8 delivery activities |
| 19650-3:2020 | Operational phase of assets | Asset information management, trigger events, AIM |
| 19650-4:2022 | Information exchange | Criteria for reviewing and accepting information containers |
| 19650-5:2020 | Security-minded approach | Sensitivity assessment, security management plan |
| 19650-6:2025 | Health and safety information | Capturing and sharing H&S risk information (replaces PAS 1192-6) |

Read [references/parts-overview.md](references/parts-overview.md) when the user needs more than
this table: what each part covers in detail, or the revision under way.

Parts 1-3 are under revision; the 2018/2020 editions apply until the new ones are
published. Status and watch list: [references/parts-overview.md](references/parts-overview.md).

National guidance: the UK BIM Framework, the most used companion guidance to the UK
National Annex, was renamed the **IMI Framework** in May 2025 (run by nima, imiframework.org;
checked 2026-12-17). It is one national example; other countries publish their own.

## How to answer common requests

**"Which edition or annex applies?"** Ask for the edition and national annex named in the
appointment documents. If none is named, default to the published edition (not the draft)
and say so. For naming, the UK annex has a pre-2021 and a 2021 field set (see `naming-convention`).

**"What do we need to do on this project?"** Identify the user's role first (appointing
party, lead appointed party or appointed party), then walk the delivery activities in
[references/process-and-cde.md](references/process-and-cde.md) and list the outputs that
role owns. Point to the matching skills: `eir-air-oir` (requirements), `bep-builder`
(BEP), `midp-tidp` (delivery plans), `naming-convention` (container IDs).

**"Which status/suitability code should this file have?"** Use the CDE state and the
status-code table in [references/process-and-cde.md](references/process-and-cde.md#uk-national-annex-status-codes).

**"Who is responsible for X?"** Use [references/roles.md](references/roles.md). The
appointing party always keeps accountability for its own information requirements
and for accepting the information model, even when it delegates the work.

**"Audit our process"** Build the checklist from the activities in
[references/process-and-cde.md](references/process-and-cde.md) (5.1 assessment and need
to 5.8 close-out) and fill one row per expected output:

| Clause | Activity | Output | Owner | Present / Partial / Missing | Evidence | Action |
|---|---|---|---|---|---|---|
| 5.1.4 | Project information standard | Information standard | Appointing party | Partial | IS-001 rev P02, no code lists | Add naming code lists before tender |

Report gaps as issues with the clause number and the role that must act. Keep the same
row set on every audit so results compare over time.

**"The client rejected our delivery"** Rejection at 5.7.4 sends the information model
back: the lead appointed party records the reasons and the containers concerned, the task
teams amend in WIP (5.6), and the model goes through authorization (5.7.2) and
submission again. A B-code is a partial acceptance with comments, not a rejection.

**"Are we ISO 19650 certified?"** ISO 19650 is not a certifiable management-system
standard like ISO 9001. Third-party verification schemes exist (for example from
certification bodies), but any compliance claim must name the party, the part and the
clauses assessed.

## Words that must stay distinct

* **Check** (5.6.3): quality assurance of form - naming, metadata, format.
* **Review and approve** (5.6.4): content review by the task team, approval for sharing.
* **Authorize** (5.7.2): by the lead appointed party, before submission.
* **Accept** (5.7.4): by the appointing party; only then is information Published for
  contractual use.

Never collapse them into one "approval". CDE states (WIP, Shared, Published, Archived)
and the codes for each: [references/process-and-cde.md](references/process-and-cde.md).

An **information container** can be a file or a structured record set (a database table,
a CDE record); naming, status and revision apply to both.

**ISO 19650-5 timing:** the appointing party runs the security triage before issuing the
information requirements (5.1). A documented outcome "no security management plan
needed" is a valid result.

## Limits

* Cannot quote or reproduce ISO or BS text or national annex tables; summaries only.
* Cannot confirm which edition or national annex a contract names: ask for it.
* Clause numbers here are for the 2018/2020 editions; the revision renumbers them. Do not
  map old clauses onto the draft.
* National legal duties (for example statutory health and safety files) are out of scope;
  point to the rules of the project's jurisdiction.

## Pitfalls

* Presenting UK National Annex rules (status codes, naming fields) as ISO 19650 itself;
  label the layer every time (see Ground rules).
* Adding the status code to the file name: under the UK National Annex status and revision
  are metadata on the container, not part of its name.
* Using S5: withdrawn in the current UK National Annex; older guidance still lists it.
* Treating Shared as contractual: only Published containers carry contractual weight.
* Citing the draft revision (merged whole-life process) as current; the 2018/2020 editions
  apply until the new ones are published.
* Reading delegation as transfer: the appointing party stays accountable for its
  requirements and for acceptance even when a third party does the work.

## Verification

Before handing over advice, check:

1. Each recommendation names the responsible role and the deliverable.
2. Statements that come from a national annex or company standard are labelled as such.
3. Clause numbers are cited only when you are sure of them; otherwise cite the part.
