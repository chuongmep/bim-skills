---
name: autocad-api
description: "Programs AutoCAD and its verticals: the .NET API in C# (commands, transactions, document locking, selection filters, side databases, XData and Xrecords), headless batch runs over many DWG files with accoreconsole (acc_batch.py), AutoLISP and Visual LISP, autoloader bundles and where AutoCAD 2026+ loads them, and reading or writing DXF in Python with ezdxf when AutoCAD is not available. Use when the user writes, debugs or deploys AutoCAD .NET or LISP code, batch-processes DWG files, ports a plug-in to .NET 8 or .NET 10, or automates drawings without AutoCAD. Not for drafting standards and DXF layer audits (autocad in modeling) or Civil 3D objects (civil3d-api)."
license: MIT
compatibility: "Needs AutoCAD on Windows and the .NET SDK to build plug-ins. acc_batch.py needs uv, Python 3.10+ and AutoCAD; the ezdxf example needs ezdxf."
---

# AutoCAD API

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Choose the tool

| Need | Use |
|---|---|
| Commands, palettes, events, full control | **.NET API** (C#), loaded with `NETLOAD` or an autoloader bundle |
| Small custom commands, works in AutoCAD LT 2024+ and on Mac | **AutoLISP** (`.lsp`), VS Code with the AutoCAD AutoLISP extension |
| Batch jobs over many DWG files without the UI | `accoreconsole.exe` with a `.scr` script through `acc_batch.py` (see Headless batch), or a .NET command that references only `AcCoreMgd` and `AcDbMgd` |
| Read or write DXF without AutoCAD (CI, servers, Python) | **ezdxf** (convert DWG to DXF with the ODA File Converter) |
| Cloud batch processing | AutoCAD Design Automation in Autodesk Platform Services |
| Highest performance, custom objects | ObjectARX (C++), only when .NET is not enough |

## .NET project

* Reference `AcCoreMgd.dll`, `AcDbMgd.dll` and `AcMgd.dll` from the ObjectARX SDK or the
  `AutoCAD.NET` NuGet package, with **Copy Local = false**.
* Target framework follows the AutoCAD release: .NET Framework 4.8 up to AutoCAD 2024,
  **.NET 8 for 2025-2026**, **.NET 10 for 2027** (and for the 2025/2026 updates that moved
  to .NET 10). Table for all Autodesk hosts: `references/porting.md` in the `revit-api`
  skill. To support several releases, multi-target one project
  (`<TargetFrameworks>net48;net8.0-windows;net10.0-windows</TargetFrameworks>`) with one
  AutoCAD reference set per target (conditional `ItemGroup` on `$(TargetFramework)`), or
  keep one project per release.
* **.NET 10 mid-cycle:** AutoCAD 2026.1.2 and 2025 Update 1.4 (and their verticals) run on
  .NET 10. .NET 8 plug-ins keep working unless a .NET 10 breaking change hits them, but a
  custom Object Enabler with C++/CLI code whose `runtimeconfig.json` pins .NET 8 cannot
  load: rebuild it for .NET 10 or delete the stale `runtimeconfig.json` (Autodesk blog
  ".NET 10 updates for 2025/2026 desktop products"; last verified: 2026-12-17).
* **COM from .NET 8/10:** reference the interop assemblies of the same AutoCAD release,
  or use `dynamic` late binding; interop assemblies from another release do not bind.
* Commands: `[CommandMethod("MYCMD")]`, with `CommandFlags.Modal` (default) or
  `CommandFlags.Session` for document switching. Start-up code goes in a class that
  implements `IExtensionApplication`.

## Rules for correct code

* **Every database access goes through a transaction:**

  ```csharp
  var doc = Application.DocumentManager.MdiActiveDocument;
  var db = doc.Database;
  using var tr = db.TransactionManager.StartTransaction();
  var layers = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
  if (!layers.Has("A-WALL"))   // setting a missing layer throws eKeyNotFound
  {
      layers.UpgradeOpen();
      var ltr = new LayerTableRecord { Name = "A-WALL" };
      layers.Add(ltr);
      tr.AddNewlyCreatedDBObject(ltr, true);
  }
  var ms = (BlockTableRecord)tr.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db), OpenMode.ForWrite);
  var line = new Line(new Point3d(0, 0, 0), new Point3d(1000, 0, 0)) { Layer = "A-WALL" };
  ms.AppendEntity(line);
  tr.AddNewlyCreatedDBObject(line, true);
  tr.Commit();   // without Commit everything is rolled back
  ```

* Open objects `ForRead` and call `UpgradeOpen()` only when you write. Check
  `IsErased` before you use an id. New objects must be added to the transaction
  (`AddNewlyCreatedDBObject`) or they leak.
* **Lock the document** (`using (doc.LockDocument())`) when you change it from a modeless
  palette, an event handler or a session command.
* **Ids:** `ObjectId` is valid only in the current session. Store the **Handle** (or
  your own data) to find objects again later.
* **Units:** values are drawing units. Read `db.Insunits` and convert at the boundary;
  never assume millimetres.
* **Layouts:** model space is the `*Model_Space` block; each layout has its own paper
  space block. Work through `LayoutManager` for layouts and viewports.
* **Selection:** use `Editor.GetSelection` with a `SelectionFilter` of `TypedValue`
  (`DxfCode.Start`, `DxfCode.LayerName`), and check `PromptStatus.OK` every time.
* **Data on objects:** XData for small values (register the application name first), an
  extension dictionary with Xrecords for structured data.
* **Batch over files:** use a side database: `new Database(false, true)`,
  `ReadDwgFile(path, FileOpenMode.OpenForReadAndAllShare, true, "")`, set
  `HostApplicationServices.WorkingDatabase` while you work and restore the previous one
  in `finally`, then `SaveAs`. Never save over the source until the output is checked.

  ```csharp
  var previous = HostApplicationServices.WorkingDatabase;
  using var side = new Database(false, true);
  side.ReadDwgFile(path, FileOpenMode.OpenForReadAndAllShare, true, "");
  try { HostApplicationServices.WorkingDatabase = side; /* work in a transaction */ }
  finally { HostApplicationServices.WorkingDatabase = previous; }
  side.SaveAs(outPath, DwgVersion.Current);
  ```

## Headless batch with accoreconsole

Run [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/autocad-api/scripts/acc_batch.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/autocad-api/scripts/acc_batch.py) instead of writing the loop again (Windows,
standard library). It copies each DWG to `--out` (never touches the source), runs
accoreconsole, decodes the UTF-16 log, flags error lines and drawings that were not saved.
Two drawings with the same name are refused (exit 2): run each folder with its own `--out`.

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/autocad-api/scripts/acc_batch.py in/ --script run.scr --out out/ --version 2027
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/autocad-api/scripts/acc_batch.py in/ --script audit.scr --out out/ --no-save-check --isolate --format json
```

Exit 1 if any drawing failed, timed out, logged an error or was not saved. `run.scr` has
one command per line and ends with a newline (`_.NETLOAD "C:/tools/MyBatch.dll"`,
`MYBATCHCMD`, `_.QSAVE`). Switches (`/product`, `/isolate`, `/ld`), a PowerShell-only loop
and the rules for DLLs that load there: [references/accoreconsole.md](references/accoreconsole.md).
Check the output files afterwards (`dxf_audit.py` in the `autocad` skill for DXF).

## ezdxf (DXF without AutoCAD)

```python
import ezdxf
from ezdxf import recover

doc, auditor = recover.readfile("plan.dxf")   # tolerant reader; plain ezdxf.readfile() raises on damage
if auditor.has_errors:
    print(len(auditor.errors), "errors found while reading")
units = doc.header.get("$INSUNITS", 0)         # 4 mm, 6 m, 1 inch, 2 foot, 0 unitless
for line in doc.modelspace().query('LINE[layer=="A-WALL"]'):
    print(line.dxf.start, line.dxf.end)        # drawing units: convert with $INSUNITS
doc.saveas("plan-out.dxf")                     # never overwrite the input
```

ezdxf reads and writes DXF only: convert DWG with the ODA File Converter first. Layer and
naming audits of DXF files: `dxf_audit.py` in the `autocad` skill.

## AutoLISP

* Commands: `(defun c:MYCMD ( / localvars) ... (princ))`. Declare local variables, and
  end with `(princ)` for a clean command line.
* Use `vl-load-com` and the `vla-` / `vlax-` functions for the ActiveX object model.
  They fail on AutoCAD LT and Mac (no ActiveX, see Limits): code for those uses plain
  AutoLISP (`entget`, `entmod`, `ssget`).
* Wrap changes in `(command "_.UNDO" "_BE")` ... `(command "_.UNDO" "_E")` so a user
  can undo them in one step. Add an `*error*` handler that restores system variables.
* Use underscore-prefixed English command names (`"_.LINE"`) so the code works in
  localised AutoCAD versions.

## Deploy

* **Autoloader bundle:** a `MyTool.bundle` folder with `PackageContents.xml` (the
  supported releases via `SeriesMin`/`SeriesMax`, and the `.dll` or `.lsp` components),
  copied to `%APPDATA%\Autodesk\ApplicationPlugins` (one user) or, for all users,
  `%ProgramFiles%\Autodesk\ApplicationPlugins` (admin install). **AutoCAD 2026 (R25.1)
  and later no longer load bundles from `%ProgramData%\Autodesk\ApplicationPlugins`**;
  installers written for 2025 and earlier must change. Table per host and year:
  `references/deployment.md` in the `revit-api` skill (last verified: 2026-12-17).
* Trusted locations: AutoCAD treats files under `%ProgramFiles%` as trusted (check the
  `SECURELOAD` help for your release); for any other folder add it to `TRUSTEDPATHS`, or
  the user gets security prompts. Sign the DLL (Authenticode) as well: AutoCAD shows the publisher in the
  load prompt (unverified that a signature alone suppresses the prompt outside trusted
  paths: test on your release).
* Installers: the same free tools as for Revit add-ins (WixSharp/WiX, Inno Setup); see
  `revit-api/references/deployment.md`.

## Limits

* **Products:** AutoCAD LT has no .NET, ObjectARX or ActiveX (AutoLISP only, from 2024).
  AutoCAD for Mac has AutoLISP without ActiveX and no .NET. AutoCAD Web has no add-in API.
* **accoreconsole** has no UI, no `AcMgd`, no plot preview, and cannot resolve objects
  that need a missing Object Enabler (they stay proxies).
* **ezdxf** cannot read DWG, cannot evaluate ACIS solids (`3DSOLID`, `REGION`, `BODY` are
  opaque SAT/SAB data), and does not render proxy entities or custom objects of verticals.
* **Design Automation** for AutoCAD (`aps-api`) is a rated cloud API with monthly limits on
  the Free tier.

## Test

* Keep the logic that does not touch AutoCAD in a plain class library, with ordinary
  unit tests.
* Test the commands on copies of real drawings with `accoreconsole` and a script, and
  compare the output (for example with `dxf_audit.py` from the `autocad` skill).

Sources: AutoCAD .NET Developer's Guide and ObjectARX SDK (Autodesk). Check the target
framework and API changes for each AutoCAD release.

## Pitfalls

* A transaction disposed without `Commit()` rolls back every change silently.
* Changing the drawing from a modeless palette, an event handler or a session command
  without `doc.LockDocument()` throws `eLockViolation`.
* An installer that still writes bundles to `%ProgramData%\Autodesk\ApplicationPlugins`
  installs a plug-in that AutoCAD 2026+ never loads.
* Localised AutoCAD rejects English command names without the `_` prefix: write `"_.LINE"`.
* A `.scr` without a final newline never runs its last command, and a command that
  prompts for input the script does not give hangs accoreconsole until the timeout.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
