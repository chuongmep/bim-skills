---
name: cde-administration
description: "Administers common data environment and collaboration platforms - Autodesk Forma (formerly Autodesk Construction Cloud, and legacy BIM 360), Trimble Connect, Bentley ProjectWise and iTwin, SharePoint for documents - project templates, folder structure aligned with ISO 19650 states (WIP, shared, published, archived), roles and permissions, onboarding and offboarding of external users, naming enforcement, audit logs, and archiving and export at project close. Use when the user sets up a project on a CDE, designs permissions, adds or removes partners, audits access, or closes and archives a project. Not for the ISO 19650 process itself (iso-19650), defining or checking file names (naming-convention, naming-convention-check) or backups (backup-security)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# CDE administration

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

The information process (states, suitability codes, approvals) comes from `iso-19650` and the BEP; file names from `naming-convention`. This skill sets up the platform to enforce them.

## 1. Account level

* Named account admins (at least two), SSO with MFA for staff, admin actions logged.
* Company directory synced; partner companies created once with a lead contact.
* Standard **project template** per project type: folders, permission sets, review/approval workflows, naming rules, issue types, notification defaults.

## 2. Folder structure

| State | Example folder | Who writes | Who reads |
|---|---|---|---|
| WIP | `01_WIP/<Org>/<Discipline>` | That task team only | That task team |
| Shared | `02_SHARED/<Org>` | Via approval workflow | All project members |
| Published | `03_PUBLISHED` | Information manager / workflow | Project members and client |
| Archived | `04_ARCHIVE` | Information manager | Read-only |

Plus `00_ADMIN` (BEP, registers) and incoming/outgoing transmittal folders if needed. Platforms differ (ACC folder permissions, ProjectWise work areas and states, SharePoint libraries with metadata): map the states to native features rather than folders alone where the platform supports it:

| Platform | Native features to use (verify names in your version) |
|---|---|
| Autodesk Forma Data Management (formerly ACC Docs) | Folder permission levels from view-only up to Manage, granted by role and company; Naming standards on folders; Reviews with approval workflows to move files to Shared or Published; Transmittals; file attributes for status and revision. ACC Docs folder permissions are inherited downward: a subfolder can be given the same or more access than its parent, never less, so keep WIP folders out from under broad parent grants (Last verified: 2026-12-17, https://help.autodesk.com/cloudhelp/ENU/BIM360D-Document-Management/files/To-Work-with-Document-Management/To-Work-with-Folders/GUID-2643FEEF-B48A-45A1-B354-797DAD628C37.html). BIM 360 Plan and BIM 360 Glue reached end of life on 2026-07-31: export or migrate their data before that date (models already linked in BIM 360 Field remain accessible; Autodesk recommends starting new projects in Autodesk Forma); check Autodesk's retired-products page for BIM 360 Docs and Design (Last verified: 2026-12, https://www.autodesk.com/support/account/manage/billing/retired-products) |
| Bentley ProjectWise | Work areas per project; states and workflows on folders or documents to model WIP → Shared → Published; deliverables management for transmittals; attributes for suitability and revision |
| SharePoint / Microsoft 365 | One library per state or a status metadata column with views; content approval or a Power Automate approval flow; retention labels for archive; sensitivity labels for confidential projects |
| Trimble Connect | Folder permissions by group; ToDos and release workflows (check current features) |

## 3. Roles and permissions

| Role | Typical rights |
|---|---|
| Project admin | Members, permissions, templates |
| Information manager | Approve and publish, manage archive |
| Task team member | Edit own WIP, view shared |
| Reviewer / client | View published, comment, review workflows |
| Viewer (site, external) | View published only |

Grant by **role and company**, not individual. Least privilege; no shared logins; review at each stage gate.

## 4. Onboarding and offboarding

* Onboarding request: name, company, role, end date, NDA/appointment confirmed. Send a one-page "how we use the CDE" guide.
* External users get project access only, with an end date where supported.
* Offboarding: remove at contract end or when a person leaves a partner company (ask partners to notify); remove desktop sync; check for files they own in WIP. Internal staff leaving the firm follow the one IT access checklist in `help-desk`.
* Prefer the partner's own identity (their SSO or a guest account tied to their domain) over accounts you create; a shared partner mailbox account breaks the audit trail.
* Quarterly access review per project: compare members with the project directory using [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/cde-administration/scripts/cde_access_review.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/cde-administration/scripts/cde_access_review.py):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/cde-administration/scripts/cde_access_review.py members.csv directory.csv --as-of 2027-01-31
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/cde-administration/scripts/cde_access_review.py members.csv directory.csv --internal-domain example.com --format issues -o access.json
  ```

  `members.csv` is the platform's member export (`email` and `permission`, optional
  `name`, `company`, `granted_via` = user, role or company); `directory.csv` is the
  project directory (`email`, `company`, `role`, `end_date`). It flags members not in the
  directory, members past their end date, rights granted to a person instead of a role or
  company, and external members with admin, manage, control or owner rights. An end date it
  cannot read, a member without an e-mail and a person listed twice with different end dates
  are findings too. Slash dates: the order is inferred from dates such as `31/10/2026`; pass
  `--date-format dmy` or `mdy` when all are ambiguous. Exit `1` when anything is flagged.
  Column names of platform exports differ: rename the header row first.

## 5. Naming and metadata enforcement

* Use platform naming standards / attribute validation where available; required metadata on upload (status, revision, suitability).
* Report non-compliant files weekly (see `naming-convention-check`) and send to the task team, not fix silently.

## 6. Audit logs

Activity logs on most platforms are kept for a limited time and their export is partial (some leave out views or downloads by viewers): export them monthly for projects with security requirements. Autodesk Forma (formerly ACC): the project activity log loads the last 31 days by default, goes back at most 12 months, exports as a report, and covers Admin, Data Management, Issues and Sheets only (Last verified: 2026-12-19, https://help.autodesk.com/cloudhelp/ENU/Docs-Admin/files/project-administration/project-activity-log/Project_Admin_Activity_Log_FAQs.html). Other platforms: unverified here, check the current admin documentation. Investigate bulk downloads by leavers and permission changes outside admins.

## 7. Project close

1. Freeze: set all members to read-only; stop sync clients.
2. Confirm final published set and registers with the information manager.
3. Export: files with folder structure and metadata, issues/RFIs/reviews reports, models in native and IFC, audit logs. Verify the export (file counts, open samples). Revit Cloud Worksharing models cannot be archived by copying a folder: download them as detached models with their links, and check that the linked models were exported too (Autodesk's [aps-migrate-rcw-addon](https://github.com/autodesk-platform-services/aps-migrate-rcw-addon) sample shows the API route).
4. Store in the firm's archive with retention per contract (`backup-security`).
5. Remove external users; downgrade or close the project to release licences/storage per the platform's terms.

Copy [assets/project-close-checklist.md](assets/project-close-checklist.md) to record each step and the export check.

## Pitfalls

* **Permissions per person.** Grant by role and company; individual grants are never
  reviewed and outlive the contract.
* **Partners leaving silently.** Partner companies rarely report leavers; set end dates
  and review access per project each quarter.
* **Fixing names silently.** Report non-compliant files to the task team; renaming them
  yourself hides the problem and breaks references.
* **Unverified close-out export.** Check file counts and open samples before removing
  users and closing the project.

## Limits

* Native features differ by plan and change often; the platform table was checked on
  2026-12-17 and names must be checked in your version.
* On platforms without workflows the skill cannot enforce ISO 19650 states: folders alone
  do not stop a file skipping a state.
* `cde_access_review.py` compares two CSV files; it does not read the platform, so an
  export taken before a change misses it.
