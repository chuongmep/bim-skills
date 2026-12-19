# Deploying a Revit add-in: free installer options

## Where Autodesk hosts load add-ins from (one home for this table)

`autocad-api`, `civil3d-api` and `navisworks-api` point here. Per-user folders are
unchanged; the **all-users** folders moved from `ProgramData` to `Program Files` for
security (only administrators can write there).

| Host and release | Per user (no admin) | All users (per-machine installer, admin) |
|---|---|---|
| Revit 2026 and earlier | `%AppData%\Autodesk\Revit\Addins\<year>\` | `%ProgramData%\Autodesk\Revit\Addins\<year>\` |
| Revit 2027 and later | same | `C:\Program Files\Autodesk\Revit\Addins\<year>\` (`ProgramData` is no longer read; `Application.AllUsersAddinsLocation` returns the new folder) |
| Bundles, Revit 2026 and earlier | `%AppData%\Autodesk\ApplicationPlugins\<Name>.bundle\` | `%ProgramData%\Autodesk\ApplicationPlugins\<Name>.bundle\` |
| Bundles, Revit 2027 and later | same | `C:\Program Files\Autodesk\ApplicationPlugins\<Name>.bundle\` |
| AutoCAD and verticals (Civil 3D) 2025 and earlier | `%AppData%\Autodesk\ApplicationPlugins\` | `%ProgramData%\Autodesk\ApplicationPlugins\` |
| AutoCAD and verticals 2026 (R25.1) and later | same | `%ProgramFiles%\Autodesk\ApplicationPlugins\`. `ProgramData` bundles are not loaded and cannot be installed (temporary admin override: DWORD `LoadFromProgramData` = 1 under `HKLM\SOFTWARE\Autodesk\AutoCAD\R25.1\<ProductId>\Applications\AcadAutoLoader`). 2027 not separately confirmed: test it |
| Navisworks | `%AppData%\Autodesk\ApplicationPlugins\` (bundle) | `<Navisworks install>\Plugins\<Name>\` |

Sources, last verified: 2026-12-17: "Revit 2027 SDK: .NET 10, API changes and additions"
and "Enhancing security by removing ProgramData support for AutoCAD plugins" (both on
blog.autodesk.io). Navisworks row: Navisworks SDK readme; no 2027 change found (unverified).

A `.bundle` holds `PackageContents.xml`, which lists one component per release
(`SeriesMin`/`SeriesMax`); it is the Autodesk App Store format. Each Revit version loads
only the build compiled for it. An installer copies the right build into each installed
version's folder, and a per-machine installer must pick the folder **by year**: one MSI
that supports 2025-2027 writes to `ProgramData` for 2025-2026 and to `Program Files` for
2027. Read the folder from `Application.AllUsersAddinsLocation` at run time rather than
hard-coding it.

## One build per runtime (.NET 8 and .NET 10)

Revit 2026.5 runs on .NET 10, as will 2025.5 (announced, release not confirmed on 2026-12-19); the base 2025 and 2026 releases run on .NET 8
(runtime table in [porting.md](porting.md)). Compatibility goes one way: a .NET 8 build
loads on .NET 10 unless it hits a .NET 10 breaking change, but a .NET 10 build does not
load on .NET 8. Recommendation: ship the .NET 8 build for every 2025 and 2026 release,
test it on the .5 updates, and build for .NET 10 only for 2027. Move 2025/2026 to a
.NET 10 build only once every user has the .5 update, and then make the installer check
the installed Revit build before copying (Autodesk forum "Revit 2025/2026 migration to
.NET 10", last verified: 2026-12-17).

## Options

| Tool | Output | Licence and cost (checked December 2026) | Pick it when |
|---|---|---|---|
| **WixSharp** (C# on top of WiX) | `.msi` | MIT. Uses WiX 4+ in WixSharp v2 (WiX 3 in v1) | You write C#; it is what the Nice3point *Revit AddIn Solution* template generates |
| **WiX Toolset** (XML `.wxs`, `WixToolset.Sdk`) | `.msi`, bundles `.exe` | Source under MS-RL. Since v6, the **Open Source Maintenance Fee** applies to users who use WiX in revenue-generating work with gross revenue ≥ US$10,000/year. v7 also needs the EULA accepted | You need full MSI control, IT deployment (GPO, Intune, SCCM) |
| **Inno Setup** (script `.iss`, **Pascal Script** in `[Code]`) | `.exe` | Free for any use, including commercial. Commercial users (revenue > US$5,000) are *asked*, not required, to buy a licence | Simple setup `.exe`, custom logic in Pascal, small teams |
| **NSIS** (`.nsi` script) | `.exe` | zlib/libpng (free, including commercial) | Very small installers, heavy scripting |
| **Autodesk `.bundle`** (zip, no installer) | folder | Free format | Autodesk App Store, or copy-to-deploy without an installer |

Inno Setup is the Pascal-based tool: the `[Code]` section holds Pascal Script functions
that run during install and uninstall.

IT departments usually ask for an **`.msi`** (silent install, Intune/SCCM). Individual
users are happy with a setup **`.exe`**. Use WixSharp or WiX for the first, Inno Setup
for the second.

## WixSharp (Nice3point Solution template)

The *Revit AddIn Solution* template contains an installer project. It is a WixSharp
console application that the build runs. `dotnet run -- pack` (ModularPipelines) builds
the bundle and the installers, one per-user and one per-machine `.msi`, each holding a
feature for every Revit version. Start from that project rather than writing WiX by hand.

WiX command-line tool (if needed): `dotnet tool install --global wix`.

## Inno Setup

Template: [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss). It installs per user
(no admin rights), copies each Revit version's build only when that Revit is installed,
and uses Pascal Script to stop when `Revit.exe` is running (checked through WMI
`Win32_Process`), so locked add-in files are never half-replaced.

```powershell
winget install --id JRSoftware.InnoSetup -e   # or the installer from jrsoftware.org
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\RevitAddin.iss
```

Check the winget id and the install path on your machine first. Inno Setup 7 may install
to a different folder.

## Before release

* **Sign** the DLLs and the installer (Authenticode). Unsigned installers trigger
  SmartScreen, and Revit can warn about unsigned add-ins.
* Keep a stable `AddInId` GUID in the `.addin` and a stable installer `UpgradeCode`
  (MSI) or `AppId` (Inno). Changing either breaks upgrades and uninstall.
* Test install, upgrade and uninstall on a clean machine, for every Revit version you
  support, with Revit closed and while it is running.
* Ship the `.addin` with `<VendorId>` and `<VendorDescription>` filled in. Revit shows
  them in the load prompt.
* A per-user install needs no admin rights. A per-machine install is what IT expects.
  Offer the one your users need, or both, as the Nice3point template does. Check that the
  per-machine installer uses the 2027 `Program Files` folder (table above).

Sources: jrsoftware.org (Inno Setup licence and ordering pages), wixtoolset/wix
README and OSMF EULA, oleg-shilo/wixsharp README, nsis.sourceforge.io/License,
Nice3point RevitTemplates wiki, all read December 2026. Licence terms change: re-check
before a commercial release.
