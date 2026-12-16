---
name: autocad-api
description: Programs AutoCAD - the .NET API in C# (project references, commands and IExtensionApplication, transactions and opening objects, document locking, model and paper space, selection filters, side databases for batch work, XData, Xrecords and extension dictionaries), headless runs with accoreconsole, AutoLISP and Visual LISP, autoloader bundles for deployment, and reading or writing DXF in Python with ezdxf when AutoCAD is not available. Use when the user writes, debugs or deploys AutoCAD .NET or LISP code, batch-processes DWG files, or automates drawings without AutoCAD. Not for drafting standards (autocad in modeling) or Civil 3D objects (civil3d-api).
---

# AutoCAD API

## Choose the tool

| Need | Use |
|---|---|
| Commands, palettes, events, full control | **.NET API** (C#), loaded with `NETLOAD` or an autoloader bundle |
| Small custom commands, works in AutoCAD LT 2024+ | **AutoLISP** (`.lsp`), VS Code with the AutoCAD AutoLISP extension |
| Batch jobs over many DWG files without the UI | `accoreconsole.exe` with a `.scr` script, or a .NET command that references only `AcCoreMgd` and `AcDbMgd` |
| Read or write DXF without AutoCAD (CI, servers, Python) | **ezdxf** (convert DWG to DXF with the ODA File Converter) |
| Cloud batch processing | AutoCAD Design Automation in Autodesk Platform Services |
| Highest performance, custom objects | ObjectARX (C++), only when .NET is not enough |

## .NET project

* Reference `AcCoreMgd.dll`, `AcDbMgd.dll` and `AcMgd.dll` from the ObjectARX SDK or the
  `AutoCAD.NET` NuGet package, with **Copy Local = false**.
* Target framework follows the AutoCAD release: .NET Framework 4.8 up to AutoCAD 2024,
  **.NET 8 from AutoCAD 2025**. Build one project per framework (multi-targeting) when you
  support both.
* Commands: `[CommandMethod("MYCMD")]`, with `CommandFlags.Modal` (default) or
  `CommandFlags.Session` for document switching. Start-up code goes in a class that
  implements `IExtensionApplication`.

## Rules for correct code

* **Every database access goes through a transaction:**

  ```csharp
  var doc = Application.DocumentManager.MdiActiveDocument;
  var db = doc.Database;
  using var tr = db.TransactionManager.StartTransaction();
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
  `HostApplicationServices.WorkingDatabase` while you work, then `SaveAs`. Never save over
  the source until the output is checked.

## AutoLISP

* Commands: `(defun c:MYCMD ( / localvars) ... (princ))`. Declare local variables, and
  end with `(princ)` for a clean command line.
* Use `vl-load-com` and the `vla-` / `vlax-` functions for the ActiveX object model.
* Wrap changes in `(command "_.UNDO" "_BE")` ... `(command "_.UNDO" "_E")` so a user
  can undo them in one step. Add an `*error*` handler that restores system variables.
* Use underscore-prefixed English command names (`"_.LINE"`) so the code works in
  localised AutoCAD versions.

## Deploy

* **Autoloader bundle:** a `MyTool.bundle` folder with `PackageContents.xml` (the
  supported releases via `SeriesMin`/`SeriesMax`, and the `.dll` or `.lsp` components),
  copied to `%APPDATA%\Autodesk\ApplicationPlugins` (one user) or
  `%PROGRAMDATA%\Autodesk\ApplicationPlugins` (all users).
* Trusted locations: add the bundle folder to `TRUSTEDPATHS`, or the user gets security
  prompts (`SECURELOAD`).
* Installers: the same free tools as for Revit add-ins (WixSharp/WiX, Inno Setup); see
  `revit-api/references/deployment.md`.

## Test

* Keep the logic that does not touch AutoCAD in a plain class library, with ordinary
  unit tests.
* Test the commands on copies of real drawings with `accoreconsole` and a script, and
  compare the output (for example with `dxf_audit.py` from the `autocad` skill).

Sources: AutoCAD .NET Developer's Guide and ObjectARX SDK (Autodesk). Check the target
framework and API changes for each AutoCAD release.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
