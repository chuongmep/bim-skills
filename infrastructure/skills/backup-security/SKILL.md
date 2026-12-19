---
name: backup-security
description: "Protects project data in an AEC office - backups (3-2-1, versioning vs backup, Microsoft 365 and CDE backup, restore tests, retention), ransomware readiness (immutable and offline copies, MFA, least privilege, patching, EDR), incident response with legal breach-notification deadlines (GDPR, NIS2), protecting central models and CDE data, and an office security baseline. Use when the user designs or reviews backups, plans restore tests, prepares for ransomware, responds to a security incident or data breach, or checks the office's technical security baseline. Not for policies, framework mapping and audits (it-governance), AI-specific controls (ai-security), building systems and OT networks (iot-integration) or CDE permissions in detail (cde-administration)."
license: MIT
---

# Backup and security

## 1. 3-2-1 (plus 1)

**3** copies, on **2** different media or services, **1** off-site, and **1** immutable or offline. Zero errors on the last restore test.

| Data | Primary | Backup copies |
|---|---|---|
| File servers / NAS (models, drawings) | On-premises | Snapshots + backup to a separate system + immutable cloud or offline copy |
| Cloud CDE (ACC, Trimble Connect, ProjectWise cloud) | Vendor cloud | Scheduled export or third-party backup of project data; vendor recycle bin is not a backup |
| Microsoft 365 / SharePoint / email | Microsoft cloud | Microsoft 365 Backup (native, pay-as-you-go, GA since 2024) or a third-party M365 backup; retention policies and the recycle bin are not a backup. Microsoft 365 Backup covers Exchange, OneDrive and SharePoint. The recovery window is set per policy, one year by default: SharePoint and OneDrive 3 or 6 months or 1-10 years, Exchange at most 2 years. Single SharePoint and OneDrive files can be restored only from the last 14 days; older points restore the whole site or account. Entra ID Premium backup (30 days, no hard-deleted objects) is in preview; Teams channel backup is not listed. Last verified: 2026-12-19 (https://learn.microsoft.com/microsoft-365/backup/backup-whats-new) |
| Cloud file systems (Panzura, Nasuni, Egnyte and similar) | Vendor cloud plus edge cache | Their snapshots are versioning: count them as backup only if a copy sits outside the tenant, on separate credentials, and is immutable |
| Servers, licence servers, databases | VMs | Image-level backup; documented rebuild |
| Source code | Git host | Mirror or backup of repositories (`devops-ci-cd`) |

**Recovery targets.** Agree with management a recovery point objective (RPO: how much
work may be lost) and a recovery time objective (RTO: how long until people work again)
per data type, for example central models RPO 1 h / RTO 4 h, project archive RPO 24 h /
RTO 5 days. Size backup frequency and restore bandwidth to meet them (restoring 5 TB over
a 1 Gbit/s line takes about 11 hours at full speed, usually two to three times longer in
practice), and test against these numbers in section 5.

## 2. Versioning vs backup

* **Versioning** (snapshots, file history, CDE versions, Revit backups) recovers from user mistakes fast, but lives on the same system: deleted or encrypted together.
* **Backup** is a separate copy, with separate credentials, that survives loss of the primary system.

## 3. Central models

* Do not back up central models with tools that lock or copy partial files during sync; back up from snapshots or outside working hours, per the vendor's guidance.
* Keep project-level archives at milestones (detached, audited copies) in addition to backups.
* Revit Cloud Worksharing models live in Autodesk's cloud, not on your file server: schedule downloads as detached models or use a third-party ACC backup, and test that exported models open (archiving: `cde-administration`).

## 4. Retention

Set by contract, law and insurance (design liability can last years after completion): e.g. daily for weeks, monthly for a year, project archives for the required period. Write it down per data type and check the backup tool enforces it.

## 5. Restore tests

- [ ] Monthly: restore random files and a central model; open them
- [ ] Quarterly: restore a full server or VM into an isolated network
- [ ] Yearly: full disaster recovery exercise with recovery time and recovery point measured against targets
- [ ] Record results in [assets/restore-test-log.csv](assets/restore-test-log.csv) (time to restore, RTO met, opened correctly); fix failures before the next test

## 6. Ransomware readiness

| Control | Minimum |
|---|---|
| MFA | All remote access, email, CDE, admin accounts; phishing-resistant for admins |
| Least privilege | No local admin for users; separate admin accounts; project share access by group |
| Patching | OS, browsers, VPN and firewalls quickly (critical in days); design apps per update rings |
| EDR | On every endpoint and server, monitored |
| Immutable / offline backups | Backup system on separate credentials, not domain-joined; immutable retention of at least 30 days, longer than a likely attacker dwell time (a 7-day window may hold only encrypted data by the time encryption is found) |
| Backup keys and console access | Backup encryption keys and the backup console's admin credentials kept offline (sealed envelope or separate vault): without them an immutable backup cannot be restored |
| Email and web filtering | Attachments and links sandboxed |
| Network | Segmented: users, servers, backups, guests, building OT (see `iot-integration`) |
| Training | Phishing awareness, report button, regular simulations |

## 7. Incident response

1. **Detect and report**: one number/channel; staff report, do not investigate.
2. **Contain**: isolate affected machines from the network (do not power off if forensics may be needed); disable compromised accounts; stop sync clients spreading encrypted files.
3. **Assess**: scope, data affected, whether personal or client data is involved.
4. **Notify**: management, insurer, legal; regulators, affected people and clients within legal and contractual deadlines. The clock often starts when you become aware: see [references/breach-notification.md](references/breach-notification.md) (GDPR 72 h, NIS2 24 h early warning).
5. **Eradicate and recover**: rebuild from known-good images; restore from clean backups (verify before restoring); reset credentials.
6. **Review**: root cause, lessons, control changes. Keep a written log from step 1.

Prepare a printed runbook and contacts (IT, MSP, insurer, incident response firm, legal) that work when systems are down: fill in [assets/incident-runbook.md](assets/incident-runbook.md) and print it.

A ransom payment decision belongs to management with legal counsel and the insurer, and
payments to sanctioned groups may be illegal; check before any payment. The plan is to
restore from backups.

## 8. Office security baseline

Technical controls only. Policies, framework mapping (ISO/IEC 27001, CIS Controls,
national schemes) and audits live in `it-governance`.

- [ ] Asset inventory of devices and software
- [ ] MFA everywhere; password manager; SSO for CDE and vendor portals
- [ ] Disk encryption on laptops; remote wipe
- [ ] Joiner/mover/leaver access changes follow the one checklist in `help-desk` (leavers same day, including CDE and vendor portals)
- [ ] External sharing of project data only via the CDE, not personal file sharing
- [ ] Admin and audit logs retained and reviewed
- [ ] Vendor and MSP access limited, logged, and time-bound
- [ ] Baseline reviewed yearly as part of the `it-governance` audit

## Pitfalls

* **Backups on domain credentials.** A domain-joined backup server is encrypted along
  with everything else; use separate credentials and an immutable copy.
* **Powering off infected machines.** Isolate them from the network instead, so evidence
  survives.
* **Late notification.** The legal clock usually starts on awareness (GDPR 72 h, NIS2
  24 h early warning); see
  [references/breach-notification.md](references/breach-notification.md).

## Limits

* The skill does not pick a backup product or estimate storage cost.
* The notification deadlines in the reference are a summary to check with counsel, not
  legal advice; they are examples of regional rules, not a complete list.
* It cannot verify that a vendor's "immutable" setting survives a compromised admin
  account: test that yourself (try to delete a restore point with the admin account).
* Cloud services change what they back up; the coverage notes in section 1 were checked
  on 2026-12-19.
