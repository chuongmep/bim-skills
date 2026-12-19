# Delivery process and CDE

Last verified: 2026-12-17.

## ISO 19650-2 delivery activities (clause 5)

| Clause | Activity | Main owner | Key outputs |
|---|---|---|---|
| 5.1 | Assessment and need | Appointing party | Appointed information manager role, PIR, project information delivery milestones (5.1.3), project information standard, production methods and procedures, reference information and shared resources, CDE set up, information protocol |
| 5.2 | Invitation to tender | Appointing party | EIR per appointment, tender response requirements and evaluation criteria |
| 5.3 | Tender response | Prospective lead appointed party | Pre-appointment BEP, capability and capacity assessment, mobilization plan, information delivery risk register |
| 5.4 | Appointment | Lead appointed party with appointing party | Confirmed (post-appointment) BEP, detailed responsibility matrix, lead appointed party's EIR for each appointed party (5.4.3), TIDPs (5.4.4), MIDP (5.4.5), appointment documents |
| 5.5 | Mobilization | Lead appointed party | Resources and IT mobilized and tested, production methods tested |
| 5.6 | Collaborative production of information | Task teams | Information produced in WIP, checked, reviewed and shared; coordination |
| 5.7 | Information model delivery | Lead appointed party, then appointing party | Information model authorized by the lead appointed party and accepted (or rejected) by the appointing party |
| 5.8 | Project close-out | Appointing party | PIM archived, lessons learned captured for future projects |

5.7 in steps: 5.7.1 submit the information model for lead appointed party authorization,
5.7.2 review and authorize it, 5.7.3 submit it for appointing party acceptance, 5.7.4
review and accept it. If 5.7.4 rejects it, the delivery team amends it (5.6) and repeats
5.7.1 to 5.7.4, recording the reasons and the containers concerned.

Activities 5.2 to 5.7 repeat for every appointment; 5.6 and 5.7 repeat for every
information delivery milestone.

## CDE states

| State | Who can see it | How it gets there | Typical code (UK NA) |
|---|---|---|---|
| Work in progress (WIP) | Producing task team | Created or edited | S0, revision P01.01, P01.02 ... |
| Shared | Delivery team(s) and, where agreed, appointing party | Task team check, review and approve | S1-S4 (and S6/S7 at milestones), preliminary revision P01, P02 ... |
| Published | Everyone authorized | Lead appointed party authorizes, appointing party accepts | A1, A2 ... An or B1 ... Bn, contractual revision C01, C02 ... ; CR for as-constructed record |
| Archived | Authorized users, read-only | Superseded or project close-out | keeps last code |

Rules worth enforcing:

* A container is in one state only; moving between states is a controlled action with a
  named approver and a recorded date.
* Shared information is for coordination and reference; only Published information is
  used for contractual purposes (construction, procurement, handover).
* Every container carries metadata: revision, status/suitability code, classification
  and the agreed naming fields.

## UK National Annex status codes

From Table NA.1 of the UK National Annex to BS EN ISO 19650-2, summarised (current
edition; check the edition your appointment names with BSI). Cross-checked against UK
BIM Framework Guidance Part C, Table 2 (2026-12-17). This is the one home for these codes in the
repository; `naming-convention` points here and keeps only the machine-readable copy in
its config.

| Code | State | Meaning | Revision |
|---|---|---|---|
| S0 | WIP | Initial status, work in progress | P01.01 ... |
| S1 | Shared | Suitable for coordination | P01 ... |
| S2 | Shared | Suitable for information | P01 ... |
| S3 | Shared | Suitable for review and comment | P01 ... |
| S4 | Shared | Suitable for stage approval | P01 ... |
| S5 | - | Withdrawn in current editions of the UK NA (older guidance used it for review and authorisation; some secondary sources still list it); do not use unless the project standard says so | - |
| S6 | Shared | Suitable for PIM authorization | P01 ... |
| S7 | Shared | Suitable for AIM authorization | P01 ... |
| A1, A2 ... An | Published | Authorized and accepted, n = stage | C01 ... |
| B1, B2 ... Bn | Published | Partially authorized and accepted, with comments | P01 ... |
| CR | Published | As-constructed record | C01 ... |


## Revision convention (UK NA)

* `P01`, `P02` ...: preliminary revisions (Shared).
* `P01.01`, `P01.02` ...: WIP versions before the next shared revision.
* `C01`, `C02` ...: contractual revisions (Published).
