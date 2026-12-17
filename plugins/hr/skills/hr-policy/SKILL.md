---
name: hr-policy
description: "Writes HR policies, handbook sections and HR letters - a standard policy structure (purpose, scope, policy, procedure, responsibilities, related documents, review date), common policies (leave, working hours and remote work, code of conduct, anti-harassment, disciplinary and grievance, expenses, IT and AI use, employee data privacy), plain language, consistency with law and contracts, versioning and acknowledgement, employee data basics (minimum data, access, retention), a warning letter template and the content of confirmation of employment and reference letters. Use when the user drafts or reviews an HR policy, handbook or HR letter, or asks how to handle employee records. Not for hiring steps (recruitment), joiner and leaver checklists (onboarding-offboarding) or review processes (performance-review)."
license: MIT
---

# HR policy

Not legal advice. Policies must agree with local labour law, data protection law,
employment contracts and any collective agreement: check local labour law and have
a qualified adviser review before publishing. Some countries fix the allowed
sanctions, the disciplinary procedure, time limits or the registration of internal work
rules in law: check these before drafting any rule.

## 1. Policy structure

| Section | Content |
|---|---|
| Purpose | Why the policy exists, in 1-2 sentences |
| Scope | Who it covers (employees, contractors, interns, locations) |
| Policy | The rules, as clear statements |
| Procedure | Steps, forms, approvals, deadlines |
| Responsibilities | Employee, manager, HR, others |
| Related documents | Other policies, forms, contract clauses |
| Control | Owner, version, approval date, next review date |

Format and version the document with `document-writer`.

## 2. Common policies

| Policy | Must cover |
|---|---|
| Leave | Types (annual, sick, parental, unpaid, public holidays), how to request, notice, carry-over, evidence |
| Working hours and remote work | Core hours, overtime and approval, remote eligibility, equipment, security, expenses |
| Code of conduct | Expected behaviour, conflicts of interest, gifts, confidentiality, use of company assets |
| Anti-harassment | Definitions with examples, how to report (more than one route), no retaliation, investigation |
| Disciplinary | Misconduct examples; the stages or sanctions the local law allows (they differ: some countries use informal → written warning → final warning → dismissal, others allow only a fixed list of statutory sanctions and require a disciplinary meeting); time limits; right to be heard and to be represented; appeal or complaint route |
| Grievance | How to raise a concern, timelines, who hears it, appeal |
| Expenses | What is claimable, limits, approval, receipts, deadline |
| IT and acceptable use | Company devices and accounts, personal devices, monitoring and what is logged (`it-governance` owns the IT policy set) |
| AI use | Approved AI tools and the data classes allowed in each (`ai-security`), disclosure when AI drafted client work, human review before anything leaves the firm, AI literacy training for staff who use AI (EU AI Act Art. 4, in force since 2025-02-02) |
| Employee data privacy | See section 4 |

## 3. Writing rules

* Plain language: short sentences, "you" and "we", define terms once.
* Rules as "must" and "may"; avoid vague "should" for obligations.
* No figures (leave days, notice periods, pay rates) that conflict with law or
  contracts; where law sets them, reference the source and check local labour law.
* One home per rule: link to other policies instead of repeating them.
* Give an example for anything open to interpretation.

## 4. Employee data privacy basics

* **Legal basis, not consent:** record one legal basis per purpose. Do not use employee
  consent as the default: the power imbalance means it is rarely freely given (under
  GDPR, EDPB Guidelines 05/2020 paras 21-22 say most processing at work cannot rest on
  consent). Use the contract, a legal obligation or legitimate interests; for special-
  category data (health, union membership, biometrics) use the employment-law ground
  the local law provides (GDPR Art. 9(2)(b)); criminal-record data only where law
  authorises it. Keep consent for genuinely optional processing (staff photos on the
  website, voluntary diversity surveys) that people can refuse with no consequence.
  Run an impact assessment where the law requires it (for example a GDPR DPIA).
* **Minimum data:** collect only what is needed for employment, pay and legal duties.
* **Access:** HR and the direct manager on a need-to-know basis; sensitive data (health,
  disciplinary, bank details) restricted further; HR files are Restricted in the
  `ai-security` data classes. Store securely (`backup-security`); breach notification
  deadlines are in `backup-security`.
* **Transparency:** tell employees what is held, why, and how to see or correct it.
* **Retention:** a schedule per record type (recruitment, personnel file, payroll,
  disciplinary), then secure deletion. Periods come from local law: check them.
* **Sharing:** only with payroll, benefits or authorities as needed, under agreements.

## 5. Versioning and acknowledgement

* Version number, change summary, approver and date on every release.
* Communicate changes before the effective date; consult staff or representatives
  where law or agreements require.
* Record each employee's acknowledgement; re-acknowledge after major changes.
* Review each policy at least on its review date or when the law changes.

## 6. HR letters

| Letter | Must contain |
|---|---|
| Warning | Date, the specific conduct or performance issue with facts, earlier discussions, expected change and by when, support offered, consequence if not improved, duration on file, right of appeal |
| Confirmation of employment | Name, job title, start date, contract type, confirmation of probation completed or employment status; salary only with consent |
| Reference letter | Facts only (title, dates, duties); opinions only if fair and evidence-based; marked confidential; with the employee's consent |

Keep letters factual and neutral, signed by an authorised person, and filed in the
personnel record. A warning letter to copy and fill in:
[assets/warning-letter.md](assets/warning-letter.md). Use `email-writer` for the covering message.

## Pitfalls

* **Fixed figures.** Leave days, notice periods or pay rates written into a policy can
  conflict with law or contracts; reference the source instead.
* **One disciplinary ladder.** Informal → written → final warning is not universal; some
  laws allow only a fixed list of sanctions with a required meeting and time limits.
  Check before drafting (section 2).
* **"Should" for obligations.** Staff read it as optional; use "must" and "may".
* **Publishing without consultation or acknowledgement.** Where law or agreements
  require consultation, do it before the effective date; record each acknowledgement.
* **Letters that overshare.** Salary in a confirmation of employment needs consent;
  opinions in a reference letter need evidence.
