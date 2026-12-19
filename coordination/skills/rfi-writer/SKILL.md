---
name: rfi-writer
description: "Drafts, reviews and tracks Requests for Information (RFIs) on construction and design projects: whether an RFI is the right tool, one clear question with references and a required-by date, the RFI log, overdue and response-time statistics, closing answers into models and drawings, and where an RFI is not a contract notice. Use when the user drafts an RFI, reviews a weak one, sets up or audits an RFI log, chases overdue responses or closes RFIs out. Not for model coordination issues (bcf-workflow), clash results (clash-triage) or general emails (email-writer)."
license: MIT
compatibility: "rfi_log_stats.py needs uv and Python 3.10+ (standard library only)."
---

# RFI writer

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

An RFI asks the party responsible for the design or contract information a formal
question that blocks work. It creates a record; use it when that record matters.

## 1. Is an RFI the right tool?

| Situation | Use |
|---|---|
| Missing, conflicting or unclear design information that blocks work | RFI |
| Geometric or model issue between disciplines, fixable in the models | BCF issue (`bcf-workflow`, `clash-triage`) |
| Informal check, early design, same team | Design query, call or meeting action (`meeting-notes`) |
| Client or contractor wants something different from the contract | Change request / variation, not an RFI |
| Approval of a submittal or material | Submittal process |

Contracts and companies name the same thing differently: technical query (TQ), request
for clarification, site query. Use the name and the procedure the contract gives.

**An RFI answer is not an instruction.** If the answer changes the work, get the
instruction or variation the contract names (signed by the person the contract
empowers) before building it; otherwise the extra cost may not be recoverable.

## 2. Structure

Start from [assets/rfi.md](assets/rfi.md); log it in
[assets/rfi-log.csv](assets/rfi-log.csv).

| Field | Content |
|---|---|
| ID | Project prefix + sequential number (`PRJ-RFI-0042`); never reused |
| Title | Short, specific: "Beam B12 level vs duct route, L3 grid C-D/4-5" |
| From / to | Raised by (company, person); addressed to the responsible party |
| Discipline | STR, ARC, MEP, ... |
| References | Drawing number + revision, model name + view, spec clause, previous RFIs |
| Location | Level, gridlines, room / zone |
| Question | One question, answerable by the addressee |
| Proposed solution | What the sender suggests, if any; marked "for consideration" |
| Impact | Cost and time impact if not answered by the date ("unknown" is allowed, stated) |
| Required by | Date, with the activity it blocks |
| Attachments | Model view or screenshot with markup, BCF file, photo, extract of the drawing |

## 3. Writing the question

* **One question per RFI.** Two questions get one answer, and the other is lost.
* State what the documents say, then what conflicts: "Drawing S-201 rev C shows beam
  soffit at +11.450; M-301 rev B routes the 600x400 duct at +11.500 below slab."
* Ask a closed question or offer options: "Confirm option A or B" beats "Please advise".
* Cite exact references; attach a marked-up view so the location is unambiguous.
* No blame, no opinion, no contract argument in the question; keep that for letters.
* Do not ask what the documents already answer; search them first.

## 4. RFI log

Columns of `assets/rfi-log.csv`: id, title, discipline, raised_by, addressed_to,
date_raised, required_by, response_period_days, date_answered, status, answer_summary,
impact_cost, impact_time, linked_documents, closed_by. Dates are ISO (`YYYY-MM-DD`).
`response_period_days` is the period the contract gives the addressee (empty: only
`required_by` counts).

| Status | Meaning |
|---|---|
| Draft | Being written / reviewed internally |
| Open | Sent, awaiting answer |
| Answered | Response received, not yet accepted |
| Closed | Answer accepted and incorporated |
| Closed - change | Answer leads to a change request |
| Void | Withdrawn or duplicate (keep the record, state why) |

Before each coordination meeting, run the log statistics (overdue list, response time
per addressee, share of RFIs that led to a change):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/rfi-writer/scripts/rfi_log_stats.py rfi-log.csv                   # table; exit 1: overdue RFI or log problem
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/rfi-writer/scripts/rfi_log_stats.py rfi-log.csv --today 2026-12-17 --format json
```

An open RFI is overdue when today is past `required_by`, or past `date_raised` +
`response_period_days`. A status outside the table above (`Sent`, `Awaiting response`)
counts as open and is listed as a log problem, as are an answer dated before the RFI, a
repeated id and a missing `date_raised`. A high "closed - change"
share on one package usually means the design was issued too early, which is worth raising with the lead designer.

## 5. Closing

1. Check the answer actually answers the question; if not, reply on the same RFI.
2. Raise a change request if the answer affects scope, cost or time (section 1).
3. Incorporate the answer in the model and drawings: revise, cloud, and cite the RFI
   number in the revision description.
4. Close the linked BCF topic with the RFI reference.
5. Record who closed it and when; file the full thread in the CDE.

## 6. Contract notices

RFIs can carry contractual weight: response periods, notice of delay, deemed
instructions. Whether an RFI counts as notice depends on the contract; **check your
contract** and send a separate formal notice when it requires one. Examples (clause
numbers checked against published commentary, last verified: 2026-12-17; read the
contract and its particular conditions, which often change periods):

* FIDIC 2017 Red Book: Sub-Clause 1.9 *Delayed Drawings or Instructions* needs a
  separate Notice when late drawings or instructions from the Engineer will cause delay
  or cost; an RFI alone is not that Notice. In the 2017 Yellow Book (contractor's
  design) Sub-Clause 1.9 is *Errors in the Employer's Requirements*, a different risk.
* FIDIC 2017 (all three books): a claim needs a Notice of Claim no later than 28 days
  after the party became aware, or should have become aware, of the event
  (Sub-Clause 20.2.1); a late Notice can lose the claim. An open RFI does not stop that
  clock.
* NEC4 ECC: notify an early warning (clause 15) as soon as a late answer threatens time
  or cost; information the Client does not provide by the date in the Accepted Programme
  is a compensation event (clause 60.1(3)), notified within eight weeks of becoming
  aware (clause 61.3; Z clauses often shorten it).
* NEC4 ECC: a reply the Project Manager or Supervisor does not give within the period the
  contract requires is its own compensation event (clause 60.1(6)). Record the period for
  reply from the Contract Data in `response_period_days`. Commentary describes this for
  any communication that needs a reply; applying it to an RFI is our reading (checked
  against NEC and law-firm commentary, not the contract text; last verified: 2026-12-19).

Late answers that delay work feed `delay-analysis` (planning); keep dates exact.

## Limits

* This skill gives drafting and tracking practice, not legal advice. Whether an RFI or
  its answer has contractual effect (notice, instruction, deemed acceptance) is decided
  by the contract and the law of the project; ask the contract administrator.
* Clause references above cover three standard forms in their unamended text only.
  Amended or bespoke contracts are common; never quote a period without reading it.
* `rfi_log_stats.py` trusts the log: a status or date typed wrongly gives a wrong overdue
  list. It does not read e-mail, the CDE or BCF to find answers that were not logged.
* It counts calendar days; working days, holidays and contract "day" definitions are
  not modelled.

## Pitfalls

* Several questions in one, or "please review attached" with no question: one gets
  answered, the rest are lost. Split them into separate RFIs.
* No drawing revision cited, so the answer applies to a superseded issue.
* Vague location ("in the plant room"): give level, gridlines and a marked-up view.
* Asking what the documents already answer, or for design the sender owns.
* No required-by date, or one that ignores the response period in the contract.
* An RFI used to argue or to record a claim, or treated as the contract notice. Write a
  letter or a separate notice (section 6; `email-writer` for the cover email).
