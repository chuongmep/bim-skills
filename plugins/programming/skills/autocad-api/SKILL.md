---
name: autocad-api
description: "Programs AutoCAD - the .NET API in C# (project references, commands and IExtensionApplication, transactions and opening objects, document locking, model and paper space, selection filters, side databases for batch work, XData, Xrecords and extension dictionaries), headless runs with accoreconsole, AutoLISP and Visual LISP, autoloader bundles for deployment, and reading or writing DXF in Python with ezdxf when AutoCAD is not available. Use when the user writes, debugs or deploys AutoCAD .NET or LISP code, batch-processes DWG files, or automates drawings without AutoCAD. Not for drafting standards (autocad in modeling) or Civil 3D objects (civil3d-api)."
license: MIT
compatibility: "Needs AutoCAD on Windows and the .NET SDK to build plug-ins."
---

# AutoCAD API

## Choose the tool

| Need | Use |
|---|---|
| Commands, palettes, events, full control | **.NET API** (C#), loaded with `NETLOAD` or an autoloader bundle |
| Small custom commands, works in AutoCAD LT 2024+ | **AutoLISP** (`.lsp`), VS Code with the AutoCAD AutoLISP extension |
| Batch jobs over many DWG files without the UI | `accoreconsole.exe` with a `.scr` script (see Headless batch), or a .NET command that references only `AcCoreMgd` and `AcDbMgd` |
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

`accoreconsole.exe` is the AutoCAD core without UI, in the AutoCAD program folder. It runs
one drawing and one script per call:

```powershell
$ver = 2027
$acc = "C:\Program Files\Autodesk\AutoCAD $ver\accoreconsole.exe"
New-Item -ItemType Directory -Force out, logs | Out-Null
Get-ChildItem in\*.dwg | ForEach-Object {
    $copy = Copy-Item $_.FullName out\ -PassThru            # never run on the source
    $before = $copy.LastWriteTimeUtc
    # accoreconsole writes UTF-16: strip the NUL characters or the grep below never matches
    $log = (& $acc /i $copy.FullName /s run.scr /l en-US | Out-String) -replace "`0", ""
    $log | Out-File "logs\$($_.BaseName).log" -Encoding utf8
    if ((Get-Item $copy.FullName).LastWriteTimeUtc -le $before) { Write-Warning "$($_.Name): not saved" }
}
Select-String -Path logs\*.log -Pattern "error|Unknown command|failed"   # exit codes are not reliable
```

`run.scr` (one command per line; the file must end with a newline):

```
_.SECURELOAD 0
_.NETLOAD "C:/tools/MyBatch.dll"
MYBATCHCMD
_.QSAVE
```

* `/i` drawing, `/s` script, `/l` language pack. The loop works on copies in `out\`, so
  `_.QSAVE` never touches the source drawings.
* Only `AcCoreMgd` and `AcDbMgd` load: a DLL that references `AcMgd` (UI, palettes,
  `Application.ShowAlertDialog`) fails to load. Commands must not prompt for input the
  script does not give.
* The process exit code does not tell you whether the commands worked: read the log for
  errors and check the output files (`dxf_audit.py` in the `autocad` skill).
* Set `SECURELOAD` back, or better, put the DLL in a trusted path (`TRUSTEDPATHS`).

## AutoLISP

* Commands: `(defun c:MYCMD ( / localvars) ... (princ))`. Declare local variables, and
  end with `(princ)` for a clean command line.
* Use `vl-load-com` and the `vla-` / `vlax-` functions for the ActiveX object model.
  AutoCAD LT 2024+ runs AutoLISP but has **no ActiveX**: `vla-`, `vlax-` and `vlr-`
  functions fail there, so code for LT uses plain AutoLISP (`entget`, `entmod`, `ssget`).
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
* Trusted locations: `%ProgramFiles%` and the autoloader folders are trusted; for any
  other folder add it to `TRUSTEDPATHS`, or the user gets security prompts
  (`SECURELOAD`). Sign the DLL (Authenticode) as well: AutoCAD shows the publisher in the
  load prompt (unverified that a signature alone suppresses the prompt outside trusted
  paths: test on your release).
* Installers: the same free tools as for Revit add-ins (WixSharp/WiX, Inno Setup); see
  `revit-api/references/deployment.md`.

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
* `ObjectId`s are valid for one session only: store the Handle to find objects later.
* In accoreconsole a DLL that references `AcMgd` does not load, the exit code says nothing
  about success, and the log is UTF-16: read the log and check the output files.
* AutoCAD LT runs AutoLISP but has no ActiveX: `vla-`, `vlax-` and `vlr-` calls fail there.
* Localised AutoCAD rejects English command names without the `_` prefix: write `"_.LINE"`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
