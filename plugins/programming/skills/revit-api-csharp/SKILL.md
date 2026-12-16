---
name: revit-api-csharp
description: Writes and reviews correct Revit API C# code with a pre-commit checklist - internal units and unit formatting (ForgeTypeId, UnitUtils, UnitFormatUtils), parameters (type vs instance, StorageType, read-only, shared GUIDs, BuiltInParameter), transactions and failures, collectors and performance, element state (groups, design options, phases, worksharing), coordinates (internal origin, base points, links) and differences between Revit versions. Use when the user writes, reviews or debugs Revit API code, asks why a parameter value or unit is wrong, or ports an add-in to a newer Revit. Not for project setup (revit-addin-scaffold), inspecting a live model (revit-lookup) or test projects (revit-testing).
---

# Revit API C#: the checklist

This skill is the one home for the rules of correct Revit API code. Go through the
checklist when writing or reviewing code; each line links to a reference with examples.
Confirm a value you are unsure of in a live model with the `revit-lookup` skill, and lock
it in with a test from the `revit-testing` skill.

## Before you commit Revit API code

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
- [ ] Checked `IsReadOnly`, and the **`bool` returned by `Set`/`SetValueString`**: a
      failed set does not throw.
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

### Coordinates ([references/coordinates.md](references/coordinates.md))

- [ ] Model coordinates are relative to the **internal origin**, in feet. Converting to
      project or survey coordinates uses `doc.ActiveProjectLocation.GetTotalTransform()`
      and the base points (`BasePoint.GetProjectBasePoint`, `BasePoint.GetSurveyPoint`).
- [ ] Geometry from linked models transformed with `RevitLinkInstance.GetTotalTransform()`.
- [ ] Family instance geometry from `GeometryInstance.GetInstanceGeometry()` (already in
      model coordinates) or `GetSymbolGeometry()` plus the instance transform.
- [ ] Project north vs true north (`ProjectPosition.Angle`) considered for orientation.

### Versions

- [ ] `ElementId.Value` (`long`, Revit 2024+) instead of `IntegerValue`; ids stored as
      `long`, never as `int`.
- [ ] Target frameworks: .NET Framework 4.8 up to Revit 2024, .NET 8 for 2025-2026,
      .NET 10 for 2027 (per the Nice3point SDK); no packages that conflict with the
      assemblies Revit ships.
- [ ] Version-specific code behind `#if REVIT2025_OR_GREATER`-style symbols (see
      `revit-addin-scaffold`), not runtime version checks scattered in code.
- [ ] Deprecated API warnings treated as work items: they are removed in a later release.

## Review procedure

1. Read the code against the checklist, section by section; report each finding with the
   line, the rule and the fix.
2. For any value or unit in doubt, check the element in RevitLookup or RevitDBExplorer.
3. If a Revit MCP server is connected, try the code on a copy of the model inside a
   transaction that rolls back, and compare the output with the expected values.
4. Add or update a `Nice3point.TUnit.Revit` test for each bug fixed.

Sources: Revit API documentation and Developer's Guide (Autodesk), revitapidocs.com,
Nice3point SDK README. API members change between releases: confirm against the API docs
for the target Revit version.
