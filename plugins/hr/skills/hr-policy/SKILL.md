---
name: hr-policy
description: "Writes and reviews HR policies, handbook sections and HR letters, and advises on the procedure behind them - what each common policy must cover, disciplinary investigations and hearings, speak-up and whistleblowing channels, staff monitoring, employee data and its legal basis, versioning and acknowledgement, warning, investigation outcome, confirmation of employment and reference letters. Use when the user drafts or reviews an HR policy, handbook or HR letter, runs a disciplinary or grievance process, or asks how to handle employee records. Not for whether a specific dismissal or sanction is lawful in a jurisdiction (ask an employment lawyer), hiring steps (recruitment), joiner and leaver checklists (onboarding-offboarding), review processes and PIPs (performance-review), the IT acceptable-use policy set (it-governance) or AI data classes (ai-security)."
license: MIT
---

# HR policy

Not legal advice. Policies must agree with local labour law, data protection law, the
contracts and any collective agreement. EU rules below are examples of one system.

## 1. Structure and writing

Use purpose, scope, policy, procedure, responsibilities, related documents and a
**control block** (owner, version, approval date, next review date). Format and version
with `document-writer`. Write rules as "must" and "may" ("should" reads as optional):
plain language for staff, which overrides the "shall" rule of `document-writer`; never mix
the two. Give an example for anything open to interpretation, and link other policies
instead of repeating them. Where law sets a figure (leave days, notice, sanctions, time limits,
retention), write `<check local law>` rather than a plausible number.

## 2. What each policy must cover

| Policy | Must cover |
|---|---|
| Leave and sickness absence | Leave types, how to request, carry-over; how and by when to report sickness, evidence, return-to-work talk, keeping in touch during long absence |
| Working hours, remote and flexible work | Core hours, overtime approval, remote eligibility, equipment, security; how to request flexible working, who decides, time limit and reasons for a refusal |
| Code of conduct | Behaviour, conflicts of interest, gifts, confidentiality, company assets, social media (personal accounts, client confidentiality, no speaking for the firm) |
| Equal opportunity and anti-harassment | Protected grounds per local law, definitions with examples, more than one reporting route, no retaliation, investigation, support |
| Health and safety | Duties of employer and staff, site rules and PPE for staff who visit sites, incident reporting, first aid, display screen work, stress and wellbeing |
| Disciplinary | Section 3; misconduct and gross misconduct examples; sanctions the local law allows (some laws fix a statutory list and require a meeting); right to be heard and accompanied; appeal |
| Grievance | How to raise a concern, timelines, who hears it, appeal; what happens when a grievance and a disciplinary case overlap |
| Speak-up (whistleblowing) | What can be reported, confidential and anonymous routes, who receives reports, acknowledgement and feedback deadlines, protection from retaliation, records |
| Expenses | What is claimable, limits, approval, receipts, deadline |
| IT, acceptable use and monitoring | Devices, accounts, personal devices (`it-governance` owns the IT policy set); monitoring rules in section 4 |
| AI use | Approved tools and the data classes allowed in each (`ai-security`), disclosure when AI drafted client work, human review before anything leaves the firm, AI literacy measures |
| Employee data | Section 5 |

EU examples, verified against the act texts:

* **Speak-up:** the Whistleblowing Directive (EU) 2019/1937 requires internal channels for
  private employers with 50 or more workers (Art. 8(3)), acknowledgement within 7 days
  and feedback within 3 months (Art. 9(1)(b) and (f)).
* **AI literacy:** EU AI Act Art. 4 as replaced by Regulation (EU) 2026/1744 (in force
  2026-07-27): providers and deployers take measures to support AI literacy of staff
  using AI, proportionate to role and tools; no specific level is guaranteed per person.
  General AI Act dates: `ai-in-aec`.
* **Pay secrecy:** the Pay Transparency Directive (EU) 2023/970 Art. 7(5) requires member
  states to prohibit contract terms that stop workers disclosing their pay; remove such
  clauses from contracts and the code of conduct.

Last verified: 2026-12-17 (texts from the EU Publications Office, the EUR-Lex source).

## 3. Disciplinary procedure

1. **Investigate first.** A named investigator who is not the decision maker; written
   statements, documents, the employee's account; a short report of facts found. Keep
   capability (performance, `performance-review`) separate from conduct.
2. **Suspension** only when needed (risk to evidence, people or clients), as a neutral act
   on full pay unless the contract and law say otherwise, for a stated short period,
   reviewed regularly, with a contact person.
3. **Hearing invitation** in writing: the allegations, the evidence, time to prepare, the
   right to be accompanied where it exists, possible outcomes.
4. **Decision** by someone not involved in the investigation, on the evidence; check how
   similar cases were handled before (consistency). Confirm in writing with the right of
   appeal; appeal heard by someone more senior where possible.
5. **Gross misconduct** (theft, fraud, violence, serious harassment, serious safety
   breaches, serious data breaches, working under the influence): dismissal without
   notice may be allowed, but the procedure (investigation, hearing, written decision)
   still applies.

## 4. Monitoring staff

Proportionate, for stated purposes, disclosed in advance, the least intrusive means;
impact assessment before introducing it where law requires. Keystroke logging, webcam
monitoring and screenshots are high risk in many jurisdictions. AI that infers emotions
at work is banned under the EU AI Act (Art. 5(1)(f)); AI used to monitor or evaluate
staff performance is high-risk (Annex III point 4(b)). Consult staff representatives
where required.

## 5. Employee data

* **Legal basis, not consent:** record one legal basis per purpose. Do not use employee
  consent as the default: the power imbalance means it is rarely freely given (under
  GDPR, EDPB Guidelines 05/2020 paras 21-22 say most processing at work cannot rest on
  consent). Use the contract, a legal obligation or legitimate interests; for special-
  category data (health, union membership, biometrics) use the employment-law ground
  the local law provides (GDPR Art. 9(2)(b)); criminal-record data only where law
  authorises it. Keep consent for genuinely optional processing (staff photos on the
  website, voluntary diversity surveys) that people can refuse with no consequence.
  Run an impact assessment where the law requires it (for example a GDPR DPIA).
* **Minimum data**, need-to-know access (HR and the direct manager; health, disciplinary
  and bank data restricted further); HR files are Restricted in the `ai-security` data
  classes. Store securely; breach notification deadlines are in `backup-security`.
* **Transparency:** tell employees what is held, why, and how to see or correct it.
* **Retention:** a schedule per record type (recruitment, personnel file, payroll,
  disciplinary, investigations), then secure deletion; periods come from local law.
* **Sharing** only with payroll, benefits or authorities as needed, under agreements.

## 6. Versioning and acknowledgement

Version, change summary, approver and date on every release; communicate before the
effective date; consult staff or representatives (works council, union) where law or
agreements require; register work rules with an authority where law requires; record
each acknowledgement; re-acknowledge after major changes; review on the review date or
when the law changes.

## 7. HR letters

| Letter | Must contain |
|---|---|
| Hearing outcome / warning | Facts found, evidence, the employee's response and why it did not change the outcome, the sanction and who decided it, expected change and by when, support, consequence, time on file, appeal route |
| Investigation outcome | Allegations, what was investigated and how, findings per allegation (upheld / not upheld / inconclusive), next step |
| Confirmation of employment | Name, title, start date, contract type, status; salary only at the employee's request |
| Reference | True, accurate and not misleading by omission; when in doubt a factual reference only (dates, title); the same policy for every leaver |

Factual and neutral, signed by an authorised person, filed in the personnel record.
Copy [assets/warning-letter.md](assets/warning-letter.md) for a warning and
[assets/investigation-outcome.md](assets/investigation-outcome.md) for the
investigator's report to the decision maker. Covering e-mails: `email-writer`.

## Limits

* This skill drafts structure and wording. It cannot tell you what the law of a given
  jurisdiction requires (statutory leave, notice, sanctions, time limits, retention
  periods); leave those as placeholders rather than plausible numbers.
* It cannot judge whether a specific sanction or dismissal is lawful or proportionate:
  refer that to an employment lawyer.
* It does not replace consultation with works councils, unions or staff representatives,
  nor registration of work rules where that is required.
* EU references are examples verified on 2026-12-17; national transposition differs and
  later amendments may apply.

## Pitfalls

* **Investigator decides the sanction.** The decision then looks prejudged; separate the
  roles, even in a small firm (borrow a manager from another team or an external HR).
* **Suspension as punishment.** Unpaid or open-ended suspension before any finding
  usually breaches the contract; keep it neutral, short and reviewed.
* **Consent forms for routine HR data.** They invite withdrawal and do not fix the basis;
  use the right legal basis (section 5).
* **Monitoring introduced quietly.** Undisclosed monitoring evidence may be unusable and
  unlawful; disclose and assess first.
* **Pay secrecy clauses** left in old contracts and handbooks after pay transparency
  rules apply.
* **Inconsistent sanctions.** A harsher outcome than for a similar earlier case invites a
  discrimination or unfairness claim; check precedents before deciding.
