---
name: it-governance
description: "Sets up IT governance for a small or mid-size organisation - decision rights (RACI), the IT policy set, change management, a scored risk register with a checker script, vendor and asset lifecycle, compliance mapping to NIST CSF 2.0, ISO/IEC 27001, CIS Controls or national schemes, KPIs, and audits. Use when the user writes IT policies, sets up an IT steering group, approves software or vendors, builds an IT risk register, maps controls to a framework, prepares for a security certification or client IT audit, or reports IT performance to management. Not for the digital strategy (digital-strategy), day-to-day support and joiner or leaver access (help-desk), backups and incident response (backup-security) or AI-specific controls and the data classification table (ai-security)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# IT governance

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Decision rights

R responsible, A accountable (one person), C consulted, I informed.

| Decision | Management | IT lead | Business owner | Digital lead | Staff |
|---|---|---|---|---|---|
| IT strategy and budget | A | R | C | C | I |
| New software or vendor | I | A (security, cost) | R (need) | C | C |
| Policy changes | A | R | C | C | I |
| Changes to production systems | I | A | C | C | I |
| Risk acceptance, rating 15+ | A (named director, with an expiry date) | R | C | I | - |
| Risk acceptance, rating below 15 | I | A | C | I | - |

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

Before each quarterly review, check the register with
[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-governance/scripts/risk_register_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-governance/scripts/risk_register_check.py)
(`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-governance/scripts/risk_register_check.py risk-register.csv`): it flags a rating that is not
likelihood × impact, scores outside 1-5, a due or review date it cannot read (slash dates
need `--date-format dmy` or `mdy` when all are ambiguous), a review date in the future, a
repeated id, ratings of 15 or more without an owner, action or due date (`TBD`, `none` and
`n/a` count as missing), overdue due dates on open risks, and risks not reviewed for more
than 90 days (`--max-age`). Exit `1` when anything is flagged; `--format issues` gives
`bim-skills/issues@1`.

## 5. Vendors and assets

* Vendor register: service, owner, contract end, notice period, data held, security
  review date, exit plan.
* Asset lifecycle: buy to standard (`workstation-standards`), record, maintain, retire
  with secure data wiping.
* Budget by category: licences, hardware, cloud, services, staff, security.

## 6. Compliance and audits

* This skill is the home for framework mapping. Pick the framework the business needs
  (client requirements, certification, insurance). Without a certification need, use the
  NIST Cybersecurity Framework 2.0 (2024; adds the Govern function to Identify, Protect,
  Detect, Respond and Recover) as the free backbone and map other frameworks on top when
  a client asks. For certification: ISO/IEC 27001:2022 with Amendment 1:2024 (climate
  change added to the context in clauses 4.1 and 4.2; auditors use the amended text). CIS
  Controls v8.1 is the current prioritised technical list. National certification schemes
  exist in several countries; check which one clients or public tenders ask for. Last
  verified: 2026-12-17 (https://www.iso.org/standard/88435.html,
  https://www.cisecurity.org/controls/v8-1). For AI use, the
  frameworks clients now ask about are ISO/IEC 42001:2023 (AI management system,
  certifiable) and the NIST AI Risk Management Framework (AI RMF 1.0, voluntary); map the
  `ai-security` controls to them the same way.
* Map each policy and each technical control (the `backup-security` baseline, the
  `ai-security` controls) to the framework's controls in one table: copy
  [assets/control-mapping.csv](assets/control-mapping.csv) (framework, control, our
  control, policy, evidence, owner, status, last tested).
* Client IT questionnaires repeat the same 60-100 questions: keep one answered master
  questionnaire with links to the evidence, and reuse it.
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
* **Risks accepted forever.** A risk acceptance without an expiry date is never looked at
  again; give each one a review date.
* **Emergency changes never written up.** Document them afterwards, or the next audit
  finds undocumented production changes.
* **No evidence kept.** Controls that exist but leave no acknowledgements, access
  reviews or restore test records fail an audit.

## Limits

* The skill does not interpret national law and does not certify anything.
* A mapping table shows coverage, not effectiveness: only evidence and tests do.
* Standards text is not reproduced; buy the standard for clause wording. Framework
  versions here were current on 2026-12-17.
* `risk_register_check.py` checks arithmetic, owners and dates, not whether the scores
  are right.
