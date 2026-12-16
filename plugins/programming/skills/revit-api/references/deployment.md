# Deploying a Revit add-in: free installer options

## Where Revit loads add-ins from

| Location | Scope | Notes |
|---|---|---|
| `%AppData%\Autodesk\Revit\Addins\<version>\` | Current user | `.addin` manifest plus a sub-folder with the DLLs; no admin rights needed |
| `%ProgramData%\Autodesk\Revit\Addins\<version>\` | All users | Needs admin rights (per-machine installer) |
| `%ProgramData%\Autodesk\ApplicationPlugins\<Name>.bundle\` (or `%AppData%\...`) | Bundle | `PackageContents.xml` lists one `.addin` per Revit version; the Autodesk App Store format |

Each Revit version loads only the build compiled for it. An installer copies the right
build into each installed version's folder.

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

Template: [templates/RevitAddin.iss](../templates/RevitAddin.iss). It installs per user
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
  Offer the one your users need, or both, as the Nice3point template does.

Sources: jrsoftware.org (Inno Setup licence and ordering pages), wixtoolset/wix
README and OSMF EULA, oleg-shilo/wixsharp README, nsis.sourceforge.io/License,
Nice3point RevitTemplates wiki, all read December 2026. Licence terms change: re-check
before a commercial release.
