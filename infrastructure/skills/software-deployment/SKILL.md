---
name: software-deployment
description: "Packages and mass-deploys design software on Windows - Microsoft Intune and Configuration Manager (SCCM), winget, silent install switches, Autodesk deployment packages and other vendor deployment tools, version and update rings, pilot groups, deploying add-ins to Program Files (Revit 2027+), ProgramData or AppData, detection rules, rollback, and software inventory. Use when the user rolls out BIM/CAD software, updates or add-ins to many workstations, builds an Intune or SCCM package, or plans an annual version upgrade. Not for building the add-in installer itself (revit-api) or CI release pipelines (devops-ci-cd)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# Software deployment

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Choose the tool

| Tool | Fits | Notes |
|---|---|---|
| **Intune** (Win32 app, `.intunewin`) | Cloud-managed, remote staff | At most 30 GB per app (last verified: 2026-12-17, https://learn.microsoft.com/intune/app-management/deployment/win32); multi-GB suites download over Delivery Optimization, so plan Connected Cache or off-hours rollout per site |
| **Configuration Manager (SCCM)** | On-premises, large packages, distribution points | Good for multi-GB design suites |
| **winget** (with a private or vetted source) | Small utilities, viewers | Check that the package and publisher are trusted |
| Group Policy / scripts | Small offices only | Weak reporting; avoid for large suites |

## 2. Build the package

* Use the vendor's **deployment tool** where one exists (e.g. Autodesk deployment packages created in the vendor portal or installer; Bentley, Graphisoft and Trimble admin installers). Follow the vendor's current admin guide for switches.
* An Autodesk deployment is frozen at the update level it was built with: build a new deployment for each update instead of layering patches on an old image.
* Wrap installers in a standard script frame such as PowerShell App Deployment Toolkit (PSADT; 4.1.x stable, 4.2 in release candidate on 2026-12-17) for one log location, closing running apps, deferrals and user prompts; Intune and SCCM then call one command.
* Record every package in [assets/package-record.md](assets/package-record.md) (copy one per package): product, exact build, language, licence type and server settings, included updates and content, silent install and uninstall commands, detection rule, reboot behaviour.
* **Detection rule**: file version or registry product code, not just a folder existing.
* Install prerequisites in the package or as dependencies (.NET, VC++ redistributables). Revit 2026.5, 2025.5 and 2027 need the .NET 10 desktop runtime: check that the vendor installer brings it, and make add-in packages depend on it.
* Replace an older package with **supersedence** (Intune or SCCM) so the old version uninstalls in order instead of two versions fighting over the same files.
* Test on a clean VM snapshot: install, launch, licence, open a sample model, uninstall.

## 3. Rings

| Ring | Who | Wait before next ring |
|---|---|---|
| 0 IT test | IT and BIM managers' test machines | Until test checklist passes |
| 1 Pilot | Power users from each discipline and office | 1-2 weeks of real project work |
| 2 Broad | Everyone not on a frozen project | - |
| Frozen | Projects that must stay on a version | Until project milestone |

Annual versions: project teams decide the version at project start (in the BEP); install new versions **side by side** and keep old ones while projects need them. Updates within a version follow the rings; avoid changing the update level mid-milestone. A vendor's runtime change inside a version goes through ring 0 together with the firm's add-ins: Revit 2026.5 (August 2026) moved to .NET 10 and the 2025 line follows with 2025.5 (release not confirmed, see `devops-ci-cd`), with no API change; an add-in that loads on .4 can still fail on .5 if it ships a dependency without .NET 10 support (last verified: 2026-12-19, https://blog.autodesk.io/autodesk-desktop-products-2025-2026-net-10-updates/). Update all Autodesk products of one release year together: AutoCAD, Civil 3D, Inventor and Vault 2026 changed runtime in the same wave.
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

After ring 0 and on any machine where an add-in does not load, list the Revit add-in manifests with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/software-deployment/scripts/addin_inventory.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/software-deployment/scripts/addin_inventory.py). It reads every `.addin` under the per-user, ProgramData and Program Files folders (or `--root` for a copied folder) and flags a 2027+ manifest still in ProgramData, a missing assembly, a duplicate `AddInId` (a bundle counts for every year it targets), a bundle whose target year cannot be determined and, with `--expect`, add-ins missing from or not on the firm's standard list. Bundle target years come from the path (for example `Contents/2027`) or from `SeriesMin`/`SeriesMax`/`AppVersion` in `PackageContents.xml`, so a yearless bundle is checked against 2027 instead of being reported missing:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/software-deployment/scripts/addin_inventory.py                       # this machine, table
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/software-deployment/scripts/addin_inventory.py --expect standard.json --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/software-deployment/scripts/addin_inventory.py --root "\\pc-042\c$\Program Files\Autodesk\Revit\Addins" --format issues -o addins.json
```

`standard.json` is `{"2026": ["My Firm Tools", "..."], "2027": [...]}` (add-in names per year). Exit `1` when anything is flagged. A bundle with no year in its path or `PackageContents.xml` is flagged `bundle-year-unknown` rather than silently skipped or reported as missing; add `SeriesMin`/`SeriesMax` to the bundle to get the ProgramData/Program Files check.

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
* **Patching an old deployment image.** Rebuild the vendor deployment for each update.

## Limits

* Silent switches, admin options and update behaviour change with each vendor release:
  the skill gives the method and the checks, not product-specific command lines.
* Not every vendor can uninstall an update; some need the base build reinstalled. Test
  rollback before the broad ring, not after.
* `addin_inventory.py` reads manifests and checks that the named assembly exists; it does
  not load the add-in, so a .NET or dependency failure inside Revit still needs a launch
  test.

## Resources

Inno Setup ([jrsoftware/issrc](https://github.com/jrsoftware/issrc)) builds simple add-in
installers when the add-in has none.
