---
name: software-deployment
description: "Packages and mass-deploys design software on Windows - Microsoft Intune and Configuration Manager (SCCM), winget, silent install switches, Autodesk deployment packages and other vendor deployment tools, version and update rings, pilot groups, deploying add-ins to Program Files (Revit 2027+), ProgramData or AppData, detection rules, rollback, and software inventory. Use when the user rolls out BIM/CAD software, updates or add-ins to many workstations, builds an Intune or SCCM package, or plans an annual version upgrade. Not for building the add-in installer itself (revit-api) or CI release pipelines (devops-ci-cd)."
license: MIT
---

# Software deployment

## 1. Choose the tool

| Tool | Fits | Notes |
|---|---|---|
| **Intune** (Win32 app, `.intunewin`) | Cloud-managed, remote staff | Large packages need good bandwidth or Delivery Optimization |
| **Configuration Manager (SCCM)** | On-premises, large packages, distribution points | Good for multi-GB design suites |
| **winget** (with a private or vetted source) | Small utilities, viewers | Check that the package and publisher are trusted |
| Group Policy / scripts | Small offices only | Weak reporting; avoid for large suites |

## 2. Build the package

* Use the vendor's **deployment tool** where one exists (e.g. Autodesk deployment packages created in the vendor portal or installer; Bentley, Graphisoft and Trimble admin installers). Follow the vendor's current admin guide for switches.
* Record for each package: product, exact build, language, licence type and server settings, included updates and content, silent install command, uninstall command, reboot behaviour.
* **Detection rule**: file version or registry product code, not just a folder existing.
* Install prerequisites in the package or as dependencies (.NET, VC++ redistributables).
* Test on a clean VM snapshot: install, launch, licence, open a sample model, uninstall.

## 3. Rings

| Ring | Who | Wait before next ring |
|---|---|---|
| 0 IT test | IT and BIM managers' test machines | Until test checklist passes |
| 1 Pilot | Power users from each discipline and office | 1-2 weeks of real project work |
| 2 Broad | Everyone not on a frozen project | - |
| Frozen | Projects that must stay on a version | Until project milestone |

Annual versions: project teams decide the version at project start (in the BEP); install new versions **side by side** and keep old ones while projects need them. Updates within a version follow the rings; avoid changing the update level mid-milestone. A vendor's runtime change inside a version (Revit 2025 and 2026 moving to .NET 10 in an update) goes through ring 0 together with the firm's add-ins.
Vendor self-updaters bypass the rings: on managed machines, control or hide Autodesk
Access (Autodesk's in-version update app) and similar tools using the vendor's admin
options (check what the current version offers), and ship updates as packages instead.

## 4. Add-ins and content

| Location | Use |
|---|---|
| Per machine, Revit 2026 and earlier: `%ProgramData%\Autodesk\Revit\Addins\<year>`; bundles `%ProgramData%\Autodesk\ApplicationPlugins\<name>.bundle` (Revit, AutoCAD and others) | Firm-standard add-ins, deployed as admin; users cannot change them |
| Per machine, **Revit 2027 and later**: `%ProgramFiles%\Autodesk\Revit\Addins\<year>`; bundles `%ProgramFiles%\Autodesk\ApplicationPlugins\<name>.bundle`. Revit 2027 no longer reads ProgramData: a package copied forward from 2026 installs but never loads | Same; set the install path and the detection rule under Program Files and check the add-in loads (Last verified: 2026-12, https://blog.autodesk.io/revit-2027-sdk-net-10-api-changes-and-additions/) |
| Per user: Revit `%AppData%\Autodesk\Revit\Addins\<year>`; bundles `%AppData%\Autodesk\ApplicationPlugins` | User-selected or pilot add-ins; no admin needed |
| Network or synced library | Templates, families, settings files pointed to by deployed config |

See `revit-api` (deployment reference) for load locations and installer formats. Deploy one version of an add-in per host version; remove the old one in the same package.

## 5. Rollback

* Keep the previous package and its uninstall command ready.
* For updates, know whether the vendor supports uninstalling an update or requires reinstalling the base build.
* Stop the rollout (pause assignment) at the first P1/P2 incident from pilot.

## 6. Inventory

Report weekly from Intune/SCCM: product, version, update level, machine, last user, and install failures. Compare with licence entitlements (`license-management`) and remove unapproved or outdated versions.

## Checklist before broad rollout

- [ ] Silent install and uninstall tested on a clean VM
- [ ] Detection rule verified
- [ ] Licensing works for named-user and network cases used
- [ ] Add-ins and content paths load (Revit 2027+: install path and detection rule under Program Files)
- [ ] Pilot sign-off from each discipline
- [ ] Rollback package ready; users told about timing and reboots

## Pitfalls

* **Detection on a folder.** A folder can exist after a failed install; detect on file
  version or product code.
* **Revit 2027 path change.** A package copied forward from 2026 installs into
  ProgramData and never loads; use Program Files for 2027 and later (section 4).
* **Vendor self-updaters.** Autodesk Access and similar tools bypass the rings; control
  them with the vendor's admin options and ship updates as packages.
* **Upgrading frozen projects.** Versions are set per project in the BEP; install side
  by side and do not change the update level mid-milestone.
* **Two add-in versions per host.** Remove the old version in the same package.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
