# Porting an add-in to a newer Revit

Last verified: 2026-12-19. Sources: Revit What's New (API) pages per year on help.autodesk.com,
"Migrating Revit to .NET 10" (Revit 2027 What's New), rvtdocs.com API diffs, the
Nice3point SDK README, and the pyRevit Revit API catalog (`revit_api_catalog.json`).

## Runtime per Revit year

| Revit | Runtime | Target framework (Nice3point SDK) |
|---|---|---|
| 2021-2024 | .NET Framework 4.8 | `net48` |
| 2025-2026 | .NET 8 | `net8.0-windows7.0` |
| 2027 | .NET 10 (install SDK 10.0.100 or later) | `net10.0-windows7.0` |

Revit 2026.5 moves the runtime to .NET 10 as well, and 2025.5 was announced to follow
(release not confirmed on 2026-12-19) (APS blog "Autodesk
desktop products 2025 / 2026 .NET 10 updates", 2026). Add-ins built for .NET 8 keep working
unless a .NET 10 breaking change hits them; those must be retargeted and rebuilt.

## Other Autodesk hosts (one home for this table)

| Host | 2023-2024 | 2025-2026 | 2027 |
|---|---|---|---|
| Revit | .NET Framework 4.8 | .NET 8 (.NET 10 from 2025.5 / 2026.5) | .NET 10 |
| AutoCAD and verticals, Civil 3D | .NET Framework 4.8 | .NET 8 (.NET 10 from 2025 Update 1.4 / 2026.1.2) | .NET 10 |
| Navisworks | .NET Framework 4.8 | .NET Framework 4.8 | unverified: check the SDK |
| Dynamo inside Revit / Civil 3D | 2.x (.NET Framework 4.8) | 3.x (.NET 8) | 4.x (.NET 10) |

Sources: "About Managed .NET Compatibility" (AutoCAD 2027 help), Navisworks publisher
guidelines on aps.autodesk.com (.NET Framework 4.8 for Navisworks 2024+), Dynamo developer
primer "Updating your packages for Dynamo 4.x".

## API removed by year (compile errors when you retarget)

| Removed in | API | Replacement |
|---|---|---|
| 2022 | `DisplayUnitType`, `UnitType` | `ForgeTypeId`: `UnitTypeId`, `SpecTypeId` |
| 2023 | `ParameterType` | `ForgeTypeId`: `SpecTypeId` |
| 2023 | `Element.GetAnalyticalModel()` and the old `AnalyticalModel` classes | `AnalyticalMember` / `AnalyticalPanel`, linked through `AnalyticalToPhysicalAssociationManager` |
| 2023 (deprecated 2022) | `Document.Create.NewFloor`, `NewSlab`, `NewFoundationSlab` | `Floor.Create(doc, curveLoops, floorTypeId, levelId)` |
| 2025 | `BuiltInParameterGroup` | `GroupTypeId` |
| 2026 | `ElementId(int)`, `ElementId.IntegerValue` | `ElementId(long)`, `ElementId.Value` |
| 2027 | `Mechanical.Zone` members, `Document.NewZone`, `MassSurfaceData*`, `RebarHookOrientation` and hook-orientation methods, many `Rebar.CreateFromCurves` overloads, `ViewportPositioning`, `STAIRS_CURVE_TYPE` | `GenericZone`, `RebarTerminationOrientation`; others in What's New |
| 2026.3 (deprecated) | `ModelPathUtils.CloudRegionUS` / `CloudRegionEMEA` | `ModelPathUtils.GetAllCloudRegions()` |
| 2027 (deprecated) | AXM import | plan a replacement |

Scan a code base for these before building: `uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/revit_compat_scan.py src/ --from 2024
--to 2027` (from the skill folder; regex rules for the rows above, skips `#if REVIT...`
blocks; exit 1 on hits, `--format issues` for issues@1). It does not replace compiling
every configuration.

Each year also removes smaller members deprecated the year before. Read the "What's New"
API page and compile with warnings on: every `[Obsolete]` warning is next year's error.

## .NET Framework 4.8 to .NET 8 (Revit 2025)

* SDK-style project with `<UseWPF>true</UseWPF>` and/or `<UseWindowsForms>true</UseWindowsForms>`.
* No AppDomains, .NET Remoting or Code Access Security. `BinaryFormatter` is obsolete in
  .NET 8 and always throws from .NET 9: switch to `System.Text.Json` or a
  binary format you control before going to Revit 2027.
* `System.Drawing.Common` is Windows-only; fine inside Revit, but keep shared logic
  projects free of it if they also run on Linux CI.
* Assembly loading: Revit loads add-ins into one context by default, so two add-ins with
  different versions of a package (Newtonsoft.Json, System.Text.Json, Microsoft.Extensions.*)
  can clash. Reference the versions Revit ships where you can, or merge with ILRepack
  (`IsRepackable` in the SDK).
* Revit 2026 manifest settings `UseRevitContext` (false) and `ContextName` put an add-in
  into its own assembly load context (optional in 2026; forum reports say it did not
  always isolate in 2026.1, unverified). Add-ins sharing a `ContextName` share one context.
* Revit 2027 adds dependencies between contexts in the manifest: `PublicAssemblies` (the
  assemblies a context offers to others; used only when the requester ships no copy of
  its own), `Dependencies` with `DependsOnClientId` (a context named by the GUID of any
  add-in in it) or `DependsOnContext` (by `ContextName`), optionally limited to some
  `AssemblyName`s, and `UseAllContextsForDependencyResolution` (default false). An
  isolated add-in that shares types with another (a core library used by several
  add-ins) must declare the dependency, or the two load separate copies and casts
  between them fail with `InvalidCastException` (rvtdocs.com "What's New 2027"; last
  verified: 2026-12-17). Third-party alternative: an `AssemblyLoadContext` per add-in
  (Nice3point Toolkit, Scotec.Revit.Isolation).

## Procedure

1. Add the new configuration (`Release.R27`) and let the SDK pick the framework.
2. Build every configuration; fix errors with `#if REVIT20xx_OR_GREATER` blocks, not
   runtime checks scattered through the code.
3. Treat each new `[Obsolete]` warning as a work item for the next year.
4. Run the `Nice3point.TUnit.Revit` tests ([testing.md](testing.md)) on each Revit year.
5. Launch each Revit, run the main commands on a test model, and check the journal for
   load errors (`FileNotFoundException`, `TypeLoadException` point to dependency clashes).
6. Update the installer so it copies the new build to the new year's add-in folder
   ([deployment.md](deployment.md); from 2027 the all-users folder is under Program Files),
   and run `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/scripts/addin_manifest_check.py` on the installed folder.
