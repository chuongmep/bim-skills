---
name: it-support
description: "Troubleshoots workstations running BIM and CAD software (Revit, AutoCAD, Civil 3D, Navisworks, MicroStation, Archicad, Tekla, SketchUp) - structured triage (reproduce, scope, recent changes), installs and repairs with vendor installers and deployment packages, licence errors for named-user and network (FlexNet) licences, certified GPU drivers, add-in conflicts, profile and cache resets, network drives and VPN performance with large models, collecting logs such as Revit journal files, and when to escalate to vendor support. Use when a user reports a crash, slow model, failed install, licence error or graphics problem on a design workstation. Not for the ticket process or setting up and removing accounts for starters and leavers (help-desk) or for model content problems like warnings and file size (revit-model-health)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# IT support for BIM and CAD workstations

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Triage first

1. **Reproduce**: exact steps, file, view, time. Screen recording if possible.
2. **Scope**: one user or many? one file or all? one machine or any? office or remote?
3. **Recent changes**: Windows updates, driver, product update, new add-in, new profile, network change.
4. **Isolate**: try another machine, another user, a local copy of the file, the app without add-ins.

| Pattern | Likely area |
|---|---|
| Many users, one file | Model content or central model location (coordinate with BIM manager) |
| One user, any file | Profile, add-in, local cache |
| One machine, any user | Drivers, hardware, install |
| Remote users only | VPN, latency, file sync |
| One model crashes on every machine | Model content: send it to `revit-model-health`, do not reinstall |
| Add-ins fail right after a Revit 2025.5/2026.5 update | .NET 10 runtime change (section 5) |

## 2. Installs and repairs

* Install from the firm's **deployment package** or managed package (see `software-deployment`), not from a personal download.
* Repair order: vendor repair from Apps & Features, then uninstall with the vendor's uninstall tool and reinstall the same build.
* Check prerequisites the installer needs (.NET runtimes, VC++ redistributables, pending reboot).
* Keep the product update level the same across a project team.

## 3. Licence errors

| Model | Typical cause | Check |
|---|---|---|
| Named user (cloud sign-in) | Not assigned, wrong account, offline too long, SSO issue | Vendor admin portal assignment; sign out and in; time and proxy settings |
| Network licence (FlexNet or similar) | Server down, all seats used, firewall, wrong server setting | Licence server status and logs, port reachability; for Autodesk the `ADSKFLEX_LICENSE_FILE` environment variable or the `LICPATH.lic` file (both name `port@server`) |
| Standalone / node-locked | Hardware change, expired | Vendor licence manager tool |

Check the entitlement type first: vendors have moved new sales to named-user licensing.
Autodesk stopped new multi-user sales in 2020 and retired multi-user subscriptions in
early February 2023 (2023-02-07 in the FAQ, 2023-02-06 in the retired-products table;
they cannot be renewed); a network licence left is old perpetual with
maintenance or a special agreement (Last verified: 2026-12,
https://www.autodesk.com/campaigns/transition-to-named-user/terms-and-conditions). So a
"network licence" error may be a user on the wrong licence type. Entitlement questions go to `license-management`.

Autodesk desktop licensing (verify for your version): Windows service *Autodesk Desktop
Licensing Service* (`AdskLicensingService`) must be running; sign-in problems involve the
*Autodesk Identity Manager* component; the licence type can be changed per product with
the vendor's licensing helper or by resetting it from the product's sign-in screen. The
log folders of both components move between releases: take the current paths from the
Autodesk knowledge base article for the error, not from memory (unverified here).

Fix via the vendor's documented tools and portals only. Never edit licence files or use unofficial tools; seat shortages go to `license-management`.

## 4. Graphics

* Use the **vendor-certified driver** for the GPU and product version (check the vendor's current certification list), not the latest gaming driver.
* Test with hardware acceleration off to confirm a graphics cause.
* When a driver fault is suspected, test once with the latest certified driver and once with the previous certified one; record both versions in the ticket.
* Check multi-monitor scaling and remote-desktop sessions (some apps fall back to software rendering).

## 5. Add-in conflicts

1. Start the app with no add-ins (move manifests aside or use the vendor's safe mode where available). Revit manifests (`.addin`) and bundles live here:

   | Revit year | This user | All users |
   |---|---|---|
   | 2026 and earlier | `%AppData%\Autodesk\Revit\Addins\<year>`, bundles `%AppData%\Autodesk\ApplicationPlugins` | `%ProgramData%\Autodesk\Revit\Addins\<year>`, `%ProgramData%\Autodesk\ApplicationPlugins` |
   | **2027 and later** | same as above | `%ProgramFiles%\Autodesk\Revit\Addins\<year>`, `%ProgramFiles%\Autodesk\ApplicationPlugins` |

   Revit 2027 no longer reads ProgramData, so an add-in "missing after the upgrade to 2027" was usually copied to the old folder (Last verified: 2026-12, https://blog.autodesk.io/revit-2027-sdk-net-10-api-changes-and-additions/). Revit 2027 also loads add-ins in isolation and adds manifest keys for shared dependencies (`Dependencies`, `PublicAssemblies` per the 2027 SDK notes; check the exact syntax there): an assembly version conflict between two add-ins is fixed in their manifests, not by copying DLLs around.

   List every manifest on the machine with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-support/scripts/addin_inventory.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-support/scripts/addin_inventory.py) (`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/it-support/scripts/addin_inventory.py`): it flags 2027+ manifests left in ProgramData, missing DLLs, duplicate `AddInId`s and DLLs built for the wrong .NET runtime. For `.bundle` add-ins it reads the target years from the path or from `PackageContents.xml` (`SeriesMin`/`SeriesMax`/`AppVersion`); a bundle whose year cannot be determined is flagged `bundle-year-unknown`. It reads files only; it does not load the add-in.
2. Re-enable in halves until the culprit is found.
3. Check the add-in version matches the host version; update or remove it; report to the add-in owner.

After an update to Revit 2026.5, or 2025.5 once installed (runtime .NET 8 to .NET 10, no API change; release status and other Autodesk products: `devops-ci-cd`), an add-in that fails to load or throws at start usually ships a dependency without .NET 10 support. Ask the add-in vendor for its .NET 10 build before rolling Revit back (Last verified: 2026-12-19, https://blog.autodesk.io/autodesk-desktop-products-2025-2026-net-10-updates/).

## 6. Profile and cache resets

Back up first, then rename (do not delete) the user's product settings folder, local cache and temp folders per the vendor's knowledge base. Revit (verify for your version): settings `%AppData%\Autodesk\Revit\Autodesk Revit <year>\Revit.ini`; cloud worksharing cache `%LocalAppData%\Autodesk\Revit\Autodesk Revit <year>\CollaborationCache` (clear only with all work synced). For worksharing products, a stale local copy is a common cause: save a new local from central. Clear the CDE desktop connector cache only with all work synced.

## 7. Network and VPN

* Large models over VPN are slow and risk corruption: prefer cloud worksharing, VDI (`workstation-standards`) or a local copy workflow agreed with the BIM manager.
* Check latency and packet loss, SMB signing/encryption overheads, antivirus scanning of model folders (use vendor-recommended exclusions approved by security), and DFS/sync conflicts.

## 8. Collect evidence

| Item | Where |
|---|---|
| Journal / log files | Revit: `%LocalAppData%\Autodesk\Revit\Autodesk Revit <year>\Journals` (newest `journal.*.txt`); other products: vendor docs |
| Crash reports (CER) | Vendor crash reporter, Windows Event Viewer (Application) |
| System info | `msinfo32`, `dxdiag`, driver version, installed updates |
| Licence logs | Licensing service and licence server debug logs |

Read-only PowerShell to attach to the ticket:

```powershell
Get-ComputerInfo -Property OsName, OsVersion, OsBuildNumber, CsModel, CsTotalPhysicalMemory
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, DriverDate
Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 10
Get-Service AdskLicensingService | Select-Object Status, StartType
Get-ChildItem "$env:AppData\Autodesk\Revit\Addins", "$env:ProgramData\Autodesk\Revit\Addins",
  "$env:ProgramFiles\Autodesk\Revit\Addins" -Filter *.addin -Recurse -ErrorAction SilentlyContinue |
  Select-Object FullName, LastWriteTime
```

## 9. Hardware the software does not support

Windows on Arm laptops (Snapdragon and similar): Revit 2027 system requirements name 64-bit Windows 11 with no Arm configuration, and other BIM authoring tools run there only through emulation if at all. Treat crashes on those machines as unsupported and move modellers to x64 hardware (`workstation-standards`). Last verified: 2026-12-17 for Revit (https://www.autodesk.com/products/revit/product-details); check each other product's system requirements.

## 10. Escalate to vendor support when

Reproducible on a clean machine with a clean profile and no add-ins; licence entitlements look correct but fail; data corruption is suspected. Send steps, versions, logs and a sample file the client allows to be shared.

## Pitfalls

* **Latest gaming driver.** Install the vendor-certified driver for the GPU and product
  version, not the newest release.
* **Wrong licence type.** A "network licence" error may be a user on the wrong
  entitlement (section 3).
* **Deleting profiles and caches.** Rename, do not delete; clear `CollaborationCache` or
  the CDE connector cache only with all work synced.
* **Reinstalling for a model fault.** A crash that follows one file on every machine is
  not fixed by a reinstall.

## Limits

* The agent cannot reach the user's machine: it gives steps and read-only commands, and
  the user or a technician runs them.
* Licence back-end faults, entitlement errors that look correct, and suspected data
  corruption need the vendor; paths and service names here change between releases.
* Certified driver lists are per product version and GPU; a driver certified for one
  year's release may not be for the next.
