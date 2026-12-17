---
name: iso-19650
description: "Explains and applies the ISO 19650 series (parts 1-6) for information management using BIM - the delivery and operational processes, roles (appointing party, lead appointed party, appointed party, task team), information requirements, common data environment (CDE) states WIP/Shared/Published/Archived and UK National Annex status codes. Use when the user asks about ISO 19650, BS EN ISO 19650, CDE workflow, information containers, suitability or status codes, project or asset information models (PIM/AIM), or how to set up a project to be ISO 19650 compliant. Not for setting up a CDE platform (see cde-administration), container names (see naming-convention) or issuing a transmittal (see transmittal)."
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

**Status (Dec 2026):** parts 1-3 are under revision (ISO/DIS 19650-1 and prEN ISO 19650-2
in progress). The draft merges the delivery process (part 2) and the operational process
(part 3) into one whole-life process in part 2 and turns part 3 into implementation
guidance. Publication is expected in 2027 (unverified). Until then the 2018/2020 editions
apply; check which edition the contract names.

## How to answer common requests

**"Which edition or annex applies?"** Ask for the edition and national annex named in the
appointment documents. If none is named, default to the published edition (see the status
note above) and say so.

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

**"Audit our process"** Build a checklist from the activities (assessment and need through
project close-out) and mark each output as present, partial or missing. Report gaps
as issues with the clause number and the role that must act.

## CDE in one paragraph

Every information container lives in exactly one state. **Work in progress** is visible
to the producing task team only. After a check, review and approval it moves to **Shared**
with a suitability code (what others may use it for). After the lead appointed party
authorises and the appointing party accepts it, it becomes **Published** (contractual use).
Superseded and historic containers go to **Archived**, which keeps the audit trail.
Revisions are preliminary (P01, P02 ...) until published, then contractual (C01 ...);
B-codes (published with comments) keep P revisions.

## Pitfalls

* Presenting UK National Annex rules (status codes, naming fields) as ISO 19650 itself;
  label the layer every time (see Ground rules).
* Adding the status code to the file name: under the UK National Annex status and revision
  are metadata on the container, not part of its name.
* Using S5: withdrawn in the current UK National Annex, though older guidance still lists
  it (see [references/process-and-cde.md](references/process-and-cde.md)).
* Treating Shared as contractual: only Published containers, authorised by the lead
  appointed party and accepted by the appointing party, carry contractual weight. B codes
  keep P revisions.
* Citing the draft revision (merged whole-life process) as current; the 2018/2020 editions
  apply until the new ones are published.
* Reading delegation as transfer: the appointing party stays accountable for its
  requirements and for acceptance even when a third party does the work.

## Verification

Before handing over advice, check:

1. Each recommendation names the responsible role and the deliverable.
2. Statements that come from a national annex or company standard are labelled as such.
3. Clause numbers are cited only when you are sure of them; otherwise cite the part.
