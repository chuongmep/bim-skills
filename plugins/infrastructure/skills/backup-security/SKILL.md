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
| Microsoft 365 / SharePoint / email | Microsoft cloud | Microsoft 365 Backup (native, pay-as-you-go, GA since 2024) or a third-party M365 backup; retention policies and the recycle bin are not a backup. Check what each covers (Exchange, OneDrive, SharePoint; Teams chat may not be included) and how long restore points are kept |
| Servers, licence servers, databases | VMs | Image-level backup; documented rebuild |
| Source code | Git host | Mirror or backup of repositories (`devops-ci-cd`) |

## 2. Versioning vs backup

* **Versioning** (snapshots, file history, CDE versions, Revit backups) recovers from user mistakes fast, but lives on the same system: deleted or encrypted together.
* **Backup** is a separate copy, with separate credentials, that survives loss of the primary system.

## 3. Central models

* Do not back up central models with tools that lock or copy partial files during sync; back up from snapshots or outside working hours, per the vendor's guidance.
* Keep project-level archives at milestones (detached, audited copies) in addition to backups.
* For cloud worksharing, schedule exports of models at milestones; test that exported models open.

## 4. Retention

Set by contract, law and insurance (design liability can last years after completion): e.g. daily for weeks, monthly for a year, project archives for the required period. Write it down per data type and check the backup tool enforces it.

## 5. Restore tests

- [ ] Monthly: restore random files and a central model; open them
- [ ] Quarterly: restore a full server or VM into an isolated network
- [ ] Yearly: full disaster recovery exercise with recovery time and recovery point measured against targets
- [ ] Record results; fix failures before the next test

## 6. Ransomware readiness

| Control | Minimum |
|---|---|
| MFA | All remote access, email, CDE, admin accounts; phishing-resistant for admins |
| Least privilege | No local admin for users; separate admin accounts; project share access by group |
| Patching | OS, browsers, VPN and firewalls quickly (critical in days); design apps per update rings |
| EDR | On every endpoint and server, monitored |
| Immutable / offline backups | Backup system on separate credentials, not domain-joined; immutable retention |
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

Prepare a printed runbook and contacts (IT, MSP, insurer, incident response firm, legal) that work when systems are down.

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

* **Versioning as backup.** Snapshots, recycle bins, CDE versions and Microsoft 365
  retention live on the primary system and go with it (section 2).
* **Backups on domain credentials.** A domain-joined backup server is encrypted along
  with everything else; use separate credentials and an immutable copy.
* **Copying central models during sync.** Back up from snapshots or outside working
  hours; partial files do not open.
* **Untested restores.** A job that reports success can still produce files that do not
  open; restore and open them monthly.
* **Powering off infected machines.** Isolate them from the network instead, so evidence
  survives.
* **Late notification.** The legal clock usually starts on awareness (GDPR 72 h, NIS2
  24 h early warning); see
  [references/breach-notification.md](references/breach-notification.md).
