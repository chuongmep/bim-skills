---
name: rfi-writer
description: "Writes and manages Requests for Information - deciding when an RFI is the right tool versus a BCF issue, design query or change request, one question per RFI, structure with references (drawing, model, spec clause, gridlines), proposed solution, cost and time impact, required-by date and attachments, clear question wording, RFI log fields and statuses, response time tracking, closing and linking answers back into model and drawings, and contract notice implications. Use when the user drafts an RFI, reviews a weak one, sets up or audits an RFI log, chases overdue responses or closes RFIs out. Not for model coordination issues (bcf-workflow), clash results (clash-triage) or general emails (email-writer)."
license: MIT
---

# RFI writer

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

An answer that changes scope, cost or time is a change, whatever the RFI says.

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

Fields: ID, title, discipline, raised by, addressed to, date raised, required by, date
answered, days open, status, answer summary, impact (cost/time Y/N), linked documents
(revisions, BCF, change request), closed by. Dates are ISO (`YYYY-MM-DD`). In Excel,
days open is `=IF(H2="",TODAY(),H2)-F2` (date answered in H, date raised in F).

| Status | Meaning |
|---|---|
| Draft | Being written / reviewed internally |
| Open | Sent, awaiting answer |
| Answered | Response received, not yet accepted |
| Closed | Answer accepted and incorporated |
| Closed - change | Answer leads to a change request |
| Void | Withdrawn or duplicate (keep the record, state why) |

Track days open against the response period in the contract; report overdue RFIs and
average response time weekly. Review the overdue list at each coordination meeting.

## 5. Closing

1. Check the answer actually answers the question; if not, reply on the same RFI.
2. Raise a change request if the answer affects scope, cost or time.
3. Incorporate the answer in the model and drawings: revise, cloud, and cite the RFI
   number in the revision description.
4. Close the linked BCF topic with the RFI reference.
5. Record who closed it and when; file the full thread in the CDE.

## 6. Contract notices

RFIs can carry contractual weight: response periods, notice of delay, deemed
instructions. Whether an RFI counts as notice depends on the contract; **check your
contract** and send a separate formal notice when it requires one. Examples:

* FIDIC 2017 (Red and Yellow Books): Sub-Clause 1.9 *Delayed Drawings or Instructions*
  needs a separate Notice when late drawings or instructions will cause delay or cost;
  an RFI alone is not that Notice.
* NEC4 ECC: notify an early warning (clause 15) as soon as a late answer threatens time
  or cost; information the Client does not provide by the date in the Accepted Programme
  is a compensation event (clause 60.1(3)), notified within eight weeks (clause 61.3).

Late answers that delay work feed `delay-analysis` (planning); keep dates exact.

## Pitfalls

* Several questions in one, or "please review attached" with no question: one gets
  answered, the rest are lost. Split them into separate RFIs.
* No drawing revision cited, so the answer applies to a superseded issue.
* Vague location ("in the plant room"): give level, gridlines and a marked-up view.
* Asking what the documents already answer, or for design the sender owns.
* No required-by date, or one that ignores the response period in the contract.
* An RFI used to argue or to record a claim, or treated as the contract notice. Write a
  letter or a separate notice (section 6; `email-writer` for the cover email).
