---
name: revit-api
description: "Revit programming in C# end to end - scaffolding add-ins with the Nice3point templates and SDK (one codebase for Revit 2023-2027, .NET 8/10), the checklist for correct API code (internal units and ForgeTypeId, type vs instance parameters, StorageType, transactions and failures, collectors, element state, coordinates, version differences), inspecting live models with RevitLookup and RevitDBExplorer, reloading with RevitAddInManager, testing with Nice3point.TUnit.Revit, packaging as MSI, EXE or .bundle, and scripts that scan code for removed APIs and check .addin manifests. Use when the user writes, reviews, debugs, tests or deploys Revit add-in or API code, an .addin manifest or installer, asks why a parameter or unit is wrong, or ports an add-in to a newer Revit (Revit 2027 migration, .NET 10). Not for Revit modelling practice (modeling plugin) or Rhino.Inside.Revit (design plugin)."
license: MIT
compatibility: "Needs Autodesk Revit 2023 or later on Windows and the .NET SDK to build add-ins."
---

# Revit API

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

One skill for Revit programming. Open the reference for the task; the checklist below is
the one home for the rules of correct Revit API code.

| Task | Read |
|---|---|
| Start an add-in, support several Revit versions, ribbon, manifest | [references/scaffold.md](references/scaffold.md) |
| Package and deploy (MSI with WixSharp/WiX, EXE with Inno Setup/NSIS, .bundle) | [references/deployment.md](references/deployment.md) |
| Find a parameter, class or value in a live model (RevitLookup, RevitDBExplorer) | [references/lookup.md](references/lookup.md) |
| Reload without restarting (RevitAddInManager), unit and integration tests (Nice3point.TUnit.Revit), CI | [references/testing.md](references/testing.md) |
| Port to a newer Revit: .NET 8/10, removed APIs by year, dependency clashes, 2027 manifest dependencies | [references/porting.md](references/porting.md) |
| Units, parameters, transactions, coordinates in depth | [references/units.md](references/units.md), [parameters.md](references/parameters.md), [transactions.md](references/transactions.md), [coordinates.md](references/coordinates.md) |
| Run code in an open model through a Revit MCP server | Test with a rolled-back transaction first (see Review procedure) |

Scripts (standard library, run from the skill folder):

* `uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/revit_compat_scan.py src/ --from 2024 --to 2027` before porting or
  reviewing: lists removed and deprecated APIs ([https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/revit_compat_scan.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/revit_compat_scan.py)).
* `uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/addin_manifest_check.py <Addins folder or build output>` before release
  and after an install: GUIDs, assembly paths, vendor id, and the folder per Revit year
  ([https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/addin_manifest_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/addin_manifest_check.py)).

Both exit 1 on findings and accept `--format issues` (issues@1). Files to copy: [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss) (Inno Setup installer, when
packaging an EXE), [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/WallTests.cs](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/WallTests.cs) and
[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/TestsConfiguration.cs](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/TestsConfiguration.cs) (a test project's first test and
its configuration). Read [references/testing-alternatives.md](references/testing-alternatives.md)
only when the project already uses another test framework (ricaun.RevitTest and others).

## The checklist

Confirm a value you are unsure of in a live model with [references/lookup.md](references/lookup.md),
and lock it in with a test from [references/testing.md](references/testing.md).

### Units ([references/units.md](references/units.md))

- [ ] Every `double` from the API is in **internal units**: feet, square feet, cubic feet,
      radians; temperatures in Kelvin. Convert at the boundary with
      `UnitUtils.ConvertToInternalUnits` / `ConvertFromInternalUnits` and `UnitTypeId`.
- [ ] No hard-coded factors (`* 304.8`) scattered in code; one conversion helper.
- [ ] Numbers shown to users follow the **project's** units: `doc.GetUnits()` with
      `UnitFormatUtils.Format`; user input parsed with `UnitFormatUtils.TryParse`.
- [ ] `ForgeTypeId` (`SpecTypeId`, `UnitTypeId`) instead of the removed `DisplayUnitType`
      and `ParameterType`.
- [ ] Comparisons of lengths use a tolerance (`Math.Abs(a - b) < 1e-9` or
      `app.ShortCurveTolerance` for geometry), never `==`.

### Parameters ([references/parameters.md](references/parameters.md))

- [ ] Access by identity: `BuiltInParameter`, `ParameterTypeId` (ForgeTypeId), or the
      shared parameter **GUID**. `LookupParameter("Name")` only for project parameters,
      knowing it breaks with renames, languages and duplicate names.
- [ ] Decided whether the value is on the **instance** or the **type**
      (`doc.GetElement(element.GetTypeId())`). Writing a type parameter changes every
      instance of that type.
- [ ] Checked `StorageType` before reading or writing (`Double`, `Integer` incl. Yes/No
      0/1, `String`, `ElementId`, `None`) and used the matching `As...`/`Set` overload.
- [ ] Checked `IsReadOnly` first (`Set` throws on a read-only parameter), then the **`bool`
      returned by `Set`/`SetValueString`**: `false` means the value was not set.
- [ ] `AsDouble()` for calculations, `AsValueString()` only for display (it is formatted,
      rounded and localised).
- [ ] Handled a missing parameter (`null`): not bound to this category, or on the type.

### Transactions and failures ([references/transactions.md](references/transactions.md))

- [ ] Every model change inside a named `Transaction` in `using`; nothing opened in an
      `IExternalCommand` with `TransactionMode.ReadOnly` or while `doc.IsModifiable` is
      already true from a caller's transaction.
- [ ] Several steps that should undo as one: `TransactionGroup.Assimilate()`; partial
      rollbacks: `SubTransaction`.
- [ ] Expected warnings handled by an `IFailuresPreprocessor`, not by dialogs that block
      batch runs; errors make the transaction roll back, and the code checks
      `TransactionStatus`.
- [ ] `doc.Regenerate()` before reading geometry, locations or bounding boxes of elements
      changed in the same transaction.
- [ ] No API call outside the Revit main thread: modeless windows and async code go
      through `ExternalEvent` / `IExternalEventHandler`.

### Collectors and performance

- [ ] Quick filters first (`OfClass`, `OfCategory`, `WhereElementIsNotElementType`,
      `ElementLevelFilter`, `BoundingBoxIntersectsFilter`), slow ones last
      (`ElementParameterFilter`, `ElementIntersectsElementFilter`, LINQ).
- [ ] Element types excluded unless wanted (`WhereElementIsNotElementType()`).
- [ ] View-scoped collector (`new FilteredElementCollector(doc, viewId)`) only when the
      result must depend on visibility in that view.
- [ ] A new collector per query: filter calls modify the collector in place.
- [ ] Geometric filters pre-filtered: `ElementIntersectsSolidFilter` over 100k+ elements
      takes minutes, so narrow first with `BoundingBoxIntersectsFilter` (rule of thumb).
      A collector over a linked document reads only; edits go to the host document.
- [ ] Large loops use `ToElementIds()` and look elements up once; no `doc.GetElement`
      inside nested loops over the same ids.

### Element state

- [ ] `element.IsValidObject` checked for elements kept across transactions, undo or
      events.
- [ ] Elements in **groups** (`GroupId`), **design options** (`DesignOption`),
      **phases** (`PHASE_CREATED`/`PHASE_DEMOLISHED`, phase-aware room lookup) and
      **linked models** handled or deliberately skipped.
- [ ] Workshared models: element ownership checked (`WorksharingUtils.GetCheckoutStatus`)
      before editing; edits of elements owned by others fail at commit or sync.
- [ ] Family documents (`doc.IsFamilyDocument`) use `FamilyManager` for parameters, and
      values are set per `FamilyType`.
- [ ] Cloud models (Forma/ACC, BIM 360): path from `ModelPathUtils.ConvertCloudGUIDsToCloudPath(region,
      projectGuid, modelGuid)`, with `region` from `ModelPathUtils.GetAllCloudRegions()` from
      Revit 2026.3 (which deprecates the `CloudRegionUS`/`CloudRegionEMEA` constants), opened with `app.OpenDocumentFile(path, options, callback)`;
      workshared ones saved by `SynchronizeWithCentral`, non-workshared by `SaveCloudModel()`,
      never by `Save()`/`SaveAs()` to a local path.
- [ ] `IUpdater` (Dynamic Model Update): registered once in `OnStartup` with a stable
      `UpdaterId` (add-in id + fixed GUID) and triggers, unregistered in `OnShutdown`;
      `Execute` runs inside the triggering transaction, so it starts none and stays fast.

### Coordinates ([references/coordinates.md](references/coordinates.md))

- [ ] Model coordinates are relative to the **internal origin**, in feet. Converting to
      project or survey coordinates uses `doc.ActiveProjectLocation.GetTotalTransform()`
      and the base points (`BasePoint.GetProjectBasePoint`, `BasePoint.GetSurveyPoint`).
- [ ] Geometry from linked models transformed with `RevitLinkInstance.GetTotalTransform()`.
- [ ] Family instance geometry from `GeometryInstance.GetInstanceGeometry()` (already in
      model coordinates) or `GetSymbolGeometry()` plus the instance transform.
- [ ] Project north vs true north (`ProjectPosition.Angle`) considered for orientation.

### Versions

- [ ] `ElementId.Value` (`long`, Revit 2024+) instead of `IntegerValue`, which is removed
      in Revit 2026; ids stored as `long`, never as `int`.
- [ ] Target frameworks: .NET Framework 4.8 up to Revit 2024, .NET 8 for 2025-2026,
      .NET 10 for 2027 (Autodesk "Migrating Revit to .NET 10"). The 2026.5 update
      runs on .NET 10 too, and 2025.5 was announced to follow (release not confirmed,
      2026-12-19), so test a .NET 8 build on the updated release as well. Compatibility is one way: a .NET 10 build does not
      load on base 2025/2026, so ship the .NET 8 build there ([references/deployment.md](references/deployment.md)).
      No packages that conflict with the assemblies Revit ships. Porting steps and removed APIs by year:
      [references/porting.md](references/porting.md).
- [ ] Version-specific code behind `#if REVIT2025_OR_GREATER`-style symbols (see
      [references/scaffold.md](references/scaffold.md)), not runtime version checks scattered in code.
- [ ] Deprecated API warnings treated as work items: they are removed in a later release.

## Review procedure

1. Run `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/revit_compat_scan.py` on the code, then read it against the checklist,
   section by section. Report one table row per finding:
   `| file:line | checklist rule | severity (critical/major/minor) | fix |`, critical first.
2. For any value or unit in doubt, check the element in RevitLookup or RevitDBExplorer.
3. If a Revit MCP server is connected, try the code on a copy of the model inside a
   transaction that rolls back, and compare the output with the expected values.
4. Add or update a `Nice3point.TUnit.Revit` test for each bug fixed.

Sources: Revit API documentation and Developer's Guide (Autodesk), revitapidocs.com,
Nice3point SDK README. API members change between releases: confirm against the API docs
for the target Revit version.

## Limits

* The Revit API runs only inside a licensed Revit process, on its main thread, inside an
  API context (command, event, external event). There is no supported headless desktop
  Revit: server-side batch work goes to the Automation API (`aps-api`). Community "core
  console" tools are unsupported and may breach the licence.
* No access to worksharing internals (central locking, borrowing across sessions); linked
  documents are read-only; most modal UI (print dialogs, the family editor UI, upgrade
  prompts) cannot be driven.
* `Document.Export` (IFC, DWG, NWC) uses the same exporters as the UI, with the same
  limits: it cannot produce output the UI cannot.
* RevitLookup and the scripts here inspect; they do not prove behaviour. Only a test run
  in the target Revit year (with `Nice3point.TUnit.Revit`) does.

## Pitfalls

* `SetValueString("3000")` reads the string in display units, so the same code writes
  different values in a metre and a millimetre project: use `Set(double)` in internal
  units ([references/units.md](references/units.md)).
* Geometry often contains empty solids (`Volume == 0`), and `GetSymbolGeometry()` is in
  family coordinates: skip the empty ones and apply the instance transform
  ([references/coordinates.md](references/coordinates.md)).
* Add-ins share one assembly load context by default: two add-ins with different versions
  of Newtonsoft.Json or System.Text.Json clash ([references/porting.md](references/porting.md)).
* Modal dialogs (missing links, upgrade prompts) block test and batch runs: use clean seed
  files saved in the target Revit version ([references/testing.md](references/testing.md)).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
