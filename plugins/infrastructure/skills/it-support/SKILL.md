---
name: it-support
description: Troubleshoots workstations running BIM and CAD software (Revit, AutoCAD, Civil 3D, Navisworks, MicroStation, Archicad, Tekla, SketchUp) - structured triage (reproduce, scope, recent changes), installs and repairs with vendor installers and deployment packages, licence errors for named-user and network (FlexNet) licences, certified GPU drivers, add-in conflicts, profile and cache resets, network drives and VPN performance with large models, collecting logs such as Revit journal files, and when to escalate to vendor support. Use when a user reports a crash, slow model, failed install, licence error or graphics problem on a design workstation. Not for the ticket process itself (help-desk) or for model content problems like warnings and file size (revit-model-health).
---

# IT support for BIM and CAD workstations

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

## 2. Installs and repairs

* Install from the firm's **deployment package** or managed package (see `software-deployment`), not from a personal download.
* Repair order: vendor repair from Apps & Features, then uninstall with the vendor's uninstall tool and reinstall the same build.
* Check prerequisites the installer needs (.NET runtimes, VC++ redistributables, pending reboot).
* Keep the product update level the same across a project team.

## 3. Licence errors

| Model | Typical cause | Check |
|---|---|---|
| Named user (cloud sign-in) | Not assigned, wrong account, offline too long, SSO issue | Vendor admin portal assignment; sign out and in; time and proxy settings |
| Network licence (FlexNet or similar) | Server down, all seats used, firewall, wrong server variable | Licence server status and logs, port reachability, `LICPATH`/ADSKFLEX settings per vendor docs |
| Standalone / node-locked | Hardware change, expired | Vendor licence manager tool |

Fix via the vendor's documented tools and portals only. Never edit licence files or use unofficial tools; seat shortages go to `license-management`.

## 4. Graphics

* Use the **vendor-certified driver** for the GPU and product version (check the vendor's current certification list), not the latest gaming driver.
* Test with hardware acceleration off to confirm a graphics cause.
* Check multi-monitor scaling and remote-desktop sessions (some apps fall back to software rendering).

## 5. Add-in conflicts

1. Start the app with no add-ins (move manifests aside or use the vendor's safe mode where available).
2. Re-enable in halves until the culprit is found.
3. Check the add-in version matches the host version; update or remove it; report to the add-in owner.

## 6. Profile and cache resets

Back up first, then rename (do not delete) the user's product settings folder, local cache and temp folders per the vendor's knowledge base. For worksharing products, a stale local copy is a common cause: save a new local from central. Clear the CDE desktop connector cache only with all work synced.

## 7. Network and VPN

* Large models over VPN are slow and risk corruption: prefer cloud worksharing, VDI (`workstation-standards`) or a local copy workflow agreed with the BIM manager.
* Check latency and packet loss, SMB signing/encryption overheads, antivirus scanning of model folders (use vendor-recommended exclusions approved by security), and DFS/sync conflicts.

## 8. Collect evidence

| Item | Where |
|---|---|
| Journal / log files | e.g. Revit journals in the user's local app data folder; vendor docs give the path per product |
| Crash reports (CER) | Vendor crash reporter, Windows Event Viewer (Application) |
| System info | `msinfo32`, `dxdiag`, driver version, installed updates |
| Licence logs | Licensing service and licence server debug logs |

## 9. Escalate to vendor support when

Reproducible on a clean machine with a clean profile and no add-ins; licence entitlements look correct but fail; data corruption is suspected. Send steps, versions, logs and a sample file the client allows to be shared.
