---
name: it-governance
description: "Sets up IT governance for a small or mid-size organisation - decision rights and roles, an IT policy set (acceptable use, access, passwords and MFA, devices, data classification, AI use, software approval), change management, risk register, vendor and contract management, IT budget and asset lifecycle, compliance mapping to frameworks such as ISO/IEC 27001, CIS Controls or national schemes, KPIs, and audits and reviews. Includes a scored risk register template. Use when the user writes IT policies, sets up an IT steering group, approves software or vendors, builds an IT risk register, maps controls to a framework, prepares for a security certification or client IT audit, or reports IT performance to management. Not for the digital strategy (digital-strategy), day-to-day support and joiner or leaver access (help-desk), backups and incident response (backup-security) or AI-specific controls and the data classification table (ai-security)."
license: MIT
---

# IT governance

## 1. Decision rights

| Decision | Who decides | Who is consulted |
|---|---|---|
| IT strategy and budget | Management with the IT lead | Digital lead, finance |
| New software or vendor | IT lead (security, cost), business owner (need) | Users, digital lead |
| Policy changes | Management | IT, HR, legal |
| Changes to production systems | Change owner (section 3) | Affected teams |
| Risk acceptance | Management (named owner) | IT lead |

Write it down; a small IT steering group (management, IT, digital, a project lead)
meets monthly or quarterly.

## 2. Policy set

Acceptable use, access control and MFA, passwords and secrets, devices and remote work,
data classification and handling (use the four classes in `ai-security` section 2; do
not define a second scheme), backup (`backup-security`), joiner, mover and leaver
access (`help-desk`), software approval and
licensing (`license-management`), AI use (`ai-security`), incident response, supplier
security. Each policy: purpose, scope, rules, responsibilities, exceptions process,
owner, review date. Keep them short and acknowledged by staff (structure in
`hr-policy` if that plugin is installed).

## 3. Change management

* Standard changes (routine, pre-approved): patching, new user, known package.
* Normal changes: request with reason, risk, test, rollback plan, approval, date.
* Emergency changes: approve fast, document after.
* Announce changes that affect users; avoid deadlines and big submissions
  (`software-deployment` for staged rollouts).

## 4. Risk register

Copy [assets/risk-register.csv](assets/risk-register.csv). Rating = likelihood ×
impact, each 1-5:

| Score | Likelihood | Impact |
|---|---|---|
| 1 | Rare (less than once in 10 years) | Minor: hours of disruption, no client effect |
| 2 | Unlikely (once in 5-10 years) | Days of disruption for one team |
| 3 | Possible (once in 1-5 years) | A missed deliverable or a reportable personal data breach |
| 4 | Likely (about once a year) | Several projects late; client claim possible |
| 5 | Almost certain (more than once a year) | Firm-wide outage of a week or more; major claim or fine |

| Rating | Action |
|---|---|
| 15-25 | Report to management at the next meeting; named owner and treatment plan with dates |
| 8-14 | Treatment plan within the quarter; reviewed by the IT steering group |
| 1-7 | Accept and monitor; review yearly |

Example: "Ransomware encrypts file server and central models" - likelihood 3, impact 5,
rating 15 → management; controls: immutable backups, EDR, MFA (`backup-security`);
action: quarterly isolated restore test, owner IT lead. Review the register quarterly.
Common risks: ransomware, data leak, key person dependency, unsupported software
(e.g. Windows 10 after its end of support), licence non-compliance, vendor failure.

## 5. Vendors and assets

* Vendor register: service, owner, contract end, notice period, data held, security
  review date, exit plan.
* Asset lifecycle: buy to standard (`workstation-standards`), record, maintain, retire
  with secure data wiping.
* Budget by category: licences, hardware, cloud, services, staff, security.

## 6. Compliance and audits

* This skill is the home for framework mapping. Pick the framework the business needs
  (client requirements, certification, insurance): ISO/IEC 27001 (2022 edition with
  Annex A controls), CIS Controls (v8.1 at the time of writing), or a national scheme
  such as UK Cyber Essentials. Check the current version before mapping. For AI use, the
  frameworks clients now ask about are ISO/IEC 42001:2023 (AI management system,
  certifiable) and the NIST AI Risk Management Framework (AI RMF 1.0, voluntary); map the
  `ai-security` controls to them the same way.
* Map each policy and each technical control (the `backup-security` baseline, the
  `ai-security` controls) to the framework's controls in one table: control, policy,
  evidence, owner, status.
* National cybersecurity and personal-data laws (system classification, data transfer
  abroad, impact assessments): check per jurisdiction with counsel and add their duties
  to the same table.
* Keep evidence: policy acknowledgements, access reviews, patch reports, restore tests,
  training records.
* Internal review yearly; fix findings with owners and dates.

## 7. KPIs

Patch compliance, MFA coverage, backup success and restore tests, ticket resolution
(`help-desk`), licence use, open high risks, overdue audit actions. Report quarterly;
build the dashboard with `powerbi-bim` or `spreadsheet-builder`.

## Pitfalls

* **A second classification scheme.** Use the four classes in `ai-security` section 2;
  do not define another in the IT policy set.
* **Risks without owners.** A rating with no named owner, treatment plan and date is
  never acted on; use the scales in section 4 so scores are comparable.
* **Old framework versions.** Map to the current edition (ISO/IEC 27001:2022, CIS
  Controls version) and check before mapping.
* **Emergency changes never written up.** Document them afterwards, or the next audit
  finds undocumented production changes.
* **No evidence kept.** Controls that exist but leave no acknowledgements, access
  reviews or restore test records fail an audit.
