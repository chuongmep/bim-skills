---
name: onboarding-offboarding
description: "Manages the HR side of the employee lifecycle - pre-boarding with right-to-work checks and written terms, first day and week for on-site and remote starters, 30-60-90 plans, buddies, policy acknowledgements, probation reviews, movers, contractors and interns, and on leaving the handover, the HR triggers for access removal, involuntary exits, equipment return, exit interviews and surveys, and final pay items. Use when the user prepares for a new starter, writes an onboarding plan or checklist, runs a probation review, handles a role change, a resignation, a dismissal or a leaver. Not for role-specific tool or BIM training (training-program), hiring (recruitment), the IT steps to create and remove accounts, licences and CDE access (help-desk), or onboarding customers or clients."
license: MIT
---

# Onboarding and offboarding

Not legal advice. Right-to-work rules, written terms, probation, notice, final pay and
records depend on the contract and local law: check them.

## 1. Pre-boarding (signed offer to day one)

* **Right to work** checked before the first working day, on original documents or the
  approved digital route, recording who checked, when and how; a check after the start
  date may give the employer no protection. Diary any expiry date for a re-check.
* **Written terms**: the contract or written statement of main terms within the deadline
  local law sets. EU example: Directive (EU) 2019/1152 Art. 5(1) requires the core items
  (parties, place, title, start date, end date if fixed-term, probation, pay, working
  time...) between the first working day and the seventh calendar day, the rest within
  one month. Last verified: 2026-12-17 (Directive text from the EU Publications Office).
* Payroll, tax and benefits set up; minimum personal data only (`hr-policy`).
* IT joiner request raised with start date and role; IT runs the joiner checklist in
  `help-desk`. Remote starters: equipment delivered at least 3 working days before day 1
  and a login test call done beforehand.
* Desk, badge, site induction and PPE where the role visits sites; first-week schedule
  and 30-60-90 draft; buddy named and given time; welcome e-mail (`email-writer`);
  team told.

## 2. First day and week

Manager welcome, equipment and login check, meet the buddy and team, intro meetings,
where documents and standards live (`knowledge-management`), one small real task with
support, end-of-week check-in. Remote starters: camera-on welcome, a short daily check-in
for week 1 and scheduled virtual coffees with the team instead of chance meetings.

Policies to acknowledge (keep the record, with evidence of where it is stored): code of
conduct, health and safety, IT and data security, AI use, data privacy, leave and working
hours, expenses, speak-up.

## 3. 30-60-90 plan and buddy

| Period | Focus | Example outcome |
|---|---|---|
| 0-30 | Learn people, processes, tools | Required training done; key tasks shadowed |
| 31-60 | Contribute with review | First piece of work delivered to standard |
| 61-90 | Own work independently | Objectives for the year agreed (`performance-review`) |

Role-specific tool and standards training: `training-program`. The buddy is a peer, not
the manager; weekly contact for the first month.

## 4. Probation

* Criteria agreed in writing at the start; monthly check-ins with notes.
* Formal review before the end date (some laws cap the length and require the result to
  be notified by the end).
* Outcome in writing: confirm, extend once with goals and support (if the contract or law
  allows extension), or end per policy. Confirmation letter content: `hr-policy`.

## 5. Movers, contractors, interns

* **Movers:** a role change is a leaver plus a joiner for access; remove old project and
  CDE rights on the move date (`help-desk` mover rows) and update the 30-60-90 plan.
* **Contractors and agency workers:** same security, H&S and policy acknowledgements;
  access end date set at creation; equipment and IP terms in their contract.
* **Interns:** a named supervisor, learning goals, real but supervised work.

## 6. Offboarding

| Step | Owner | Detail |
|---|---|---|
| Exit recorded | HR | Date, notice, last working day, written acknowledgement |
| Data hold check | HR, legal | Open grievance, investigation or claim? Suspend deletion of mailbox, files, chat and device before any account is removed or wiped, and tell IT; record who lifts the hold |
| Handover | Manager | Open work, contacts, files, shared-vault entries, recorded in `knowledge-management` |
| Ownership transfer | Manager, IT | Files in the leaver's personal cloud storage and mailbox, owned automations, before the account is deleted |
| Communication | Manager | Clients and team told who takes over what, agreed wording |
| Access removal | HR triggers, IT runs | Leaver request raised; `help-desk` leaver checklist (sessions, tokens, MFA, shared secrets) on the last day |
| Equipment and data | IT, facilities | Laptop, phone, badge, keys against the asset register; company data removed from personal devices |
| Reminders | HR | Confidentiality, IP and any restrictive covenants, in writing |
| Exit interview | HR | Reasons, what to keep and change; see below |
| Final pay | HR, payroll | Pay to last day, unused leave, deductions, severance where due, documents owed (deadlines: local law) |
| Records | HR | Archive, retention rule applied (`hr-policy`) unless a data hold is open |

**Involuntary exits.** Prepare access removal, the letter, the handover plan and the
equipment collection before the meeting; remove access during or right after it. Do not
ask the person to hand over passwords; reset instead. Weigh the risk before asking
someone to work their notice; use garden leave where the contract allows it.

**Exit feedback.** Last-day interviews get guarded answers: add a short anonymous survey
2-4 weeks after leaving and run stay interviews with current staff to catch reasons before
people resign. Report trends only for groups large enough that no one can be identified.

Copy [assets/onboarding-checklist.md](assets/onboarding-checklist.md) for one person's
joiner and leaver checklist with owner, date and evidence columns.

## Limits

* This skill plans and tracks the HR steps. It does not create or remove accounts (that is
  `help-desk`), cannot calculate final pay, leave payout, tax or severance (payroll and
  local law), and cannot decide whether a probation extension or a dismissal is lawful.
* Right-to-work rules, probation length, notice and documents owed to a leaver are
  jurisdiction-specific: leave them as placeholders.
* Exit-interview data is small and biased towards those willing to talk; treat trends as
  signals.

## Pitfalls

* **Right-to-work checked on day one or later**, or a copy kept with no record of who
  checked it.
* **Account deleted before ownership transfer**: personal cloud files and owned flows go
  with it.
* **Movers keep old access**: a promotion or project change without the leaver half of
  the mover checklist.
* **Leaver told before access is planned**: in an involuntary exit, the meeting and the
  access removal are scheduled together.
* **Probation reviewed after the end date**, when some laws treat the person as confirmed.
