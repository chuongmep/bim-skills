---
name: it-governance
description: Sets up IT governance for a small or mid-size organisation - decision rights and roles, an IT policy set (acceptable use, access, passwords and MFA, devices, data classification, AI use, software approval), change management, risk register, vendor and contract management, IT budget and asset lifecycle, compliance mapping to frameworks such as ISO/IEC 27001, CIS Controls or national schemes, KPIs, and audits and reviews. Use when the user writes IT policies, sets up an IT steering group, approves software or vendors, builds an IT risk register, prepares for a security certification or client IT audit, or reports IT performance to management. Not for the digital strategy (digital-strategy), day-to-day support (help-desk) or AI-specific controls (ai-security).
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
data classification and handling, backup (`backup-security`), software approval and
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

Risk, cause, impact, likelihood, rating, owner, controls, actions, due date, status.
Review quarterly; top risks go to management. Common: ransomware, data leak, key person
dependency, unsupported software, licence non-compliance, vendor failure.

## 5. Vendors and assets

* Vendor register: service, owner, contract end, notice period, data held, security
  review date, exit plan.
* Asset lifecycle: buy to standard (`workstation-standards`), record, maintain, retire
  with secure data wiping.
* Budget by category: licences, hardware, cloud, services, staff, security.

## 6. Compliance and audits

* Map policies and controls to the framework the business needs (client requirements,
  certification, insurance); check the current version of the framework.
* Keep evidence: policy acknowledgements, access reviews, patch reports, restore tests,
  training records.
* Internal review yearly; fix findings with owners and dates.

## 7. KPIs

Patch compliance, MFA coverage, backup success and restore tests, ticket resolution
(`help-desk`), licence use, open high risks, overdue audit actions. Report quarterly;
build the dashboard with `powerbi-bim` or `spreadsheet-builder`.
