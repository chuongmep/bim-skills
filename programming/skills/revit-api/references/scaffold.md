# Revit add-in scaffold

Default stack for new add-ins: **Nice3point templates + SDK + Toolkit + Extensions**. They
remove the boilerplate (manifests, multi-version builds, deployment, threading helpers)
and are widely used in the Revit developer community. For a single small command with no
dependencies, a plain project with an `.addin` manifest (section 5) is fine too.

## 1. Create the project

```bash
dotnet new install Nice3point.Revit.Templates
dotnet new list revit                 # exact short names of the installed templates
dotnet new revit-addin -n MyAddin     # single-project add-in
```

Templates in the package (wiki, December 2026):

| Template | Use |
|---|---|
| Revit AddIn | Single-project add-in; UI, dependency injection and logging are optional features |
| Revit AddIn Application / Revit AddIn Module | Entry project and modules of a multi-project add-in |
| Revit Service Defaults | Shared service configuration for multi-project add-ins |
| Revit AddIn Solution | Whole solution: build system (ModularPipelines), WixSharp `.msi` installer, CI/CD |
| Revit Test | Integration tests with TUnit (see [testing.md](testing.md)) |
| Revit Benchmark | BenchmarkDotNet benchmarks on the Revit thread |

By default the templates support **Revit 2023-2027**. Rider and Visual Studio show the
templates in the New Project dialog after installation. The solution's build project
needs the .NET 11 SDK; the add-ins themselves build without it.

## 2. The MSBuild SDK: one codebase, many Revit versions

Projects use the SDK in the project element:

```xml
<Project Sdk="Nice3point.Revit.Sdk/<version>">
```

* The Revit version comes from the **build configuration name**: `Release.R25`,
  `Release.2025` and `2025 Release` all target Revit 2025. Or set
  `<RevitVersion>2025</RevitVersion>`.
* The SDK picks the target framework from the version:

  | Revit | Target framework |
  |---|---|
  | 2021-2024 | `net48` |
  | 2025-2026 | `net8.0-windows7.0` |
  | 2027+ | `net10.0-windows7.0` |

* It defines `REVIT2025`, `REVIT2025_OR_GREATER`-style symbols per configuration for
  version-specific code:

  ```csharp
  #if REVIT2024_OR_GREATER
      var id = element.Id.Value;          // long ids since 2024
  #else
      var id = element.Id.IntegerValue;
  #endif
  ```

* Useful properties: `DeployAddin` (copy to `%AppData%\Autodesk\Revit\Addins` after build),
  `PublishAddin` (to `bin\publish`), `LaunchRevit`/`StartProgram`/`StartArguments`
  (debugging), `IsRepackable` (merge dependencies with ILRepack), `ImplicitRevitUsings`.
* Global usings are added implicitly for `Autodesk.Revit.DB` and the Nice3point packages you reference.

Reference Revit and Nice3point packages with the version property, so each configuration
gets the matching build:

```xml
<PackageReference Include="Nice3point.Revit.Api.RevitAPI" Version="$(RevitVersion).*"/>
<PackageReference Include="Nice3point.Revit.Api.RevitAPIUI" Version="$(RevitVersion).*"/>
<PackageReference Include="Nice3point.Revit.Toolkit" Version="$(RevitVersion).*"/>
<PackageReference Include="Nice3point.Revit.Extensions" Version="$(RevitVersion).*"/>
```

Other API packages: `Nice3point.Revit.Api.RevitAPIIFC`, `.AdWindows`, `.UIFramework`,
`.UIFrameworkServices`, `.RevitAddInUtility`, `.RevitAPIMacros`, `.RevitNET`. The template
sets these up; check the generated `.csproj` before adding references by hand (for
example how Revit assemblies are kept out of the output folder).

## 3. Toolkit: commands, applications, events

`Nice3point.Revit.Toolkit` replaces the raw `IExternalCommand`/`IExternalApplication`
boilerplate:

```csharp
[Transaction(TransactionMode.Manual)]
public class CountWallsCommand : ExternalCommand
{
    public override void Execute()
    {
        var document = Application.ActiveUIDocument.Document;
        var count = document.CollectElements().OfClass<Wall>().ToElements().Count; // Extensions
        TaskDialog.Show("Walls", $"{count} walls");
    }
}

public class Application : ExternalApplication
{
    public override void OnStartup()
    {
        var panel = Application.CreatePanel("Tools", "MyAddin");
        panel.AddPushButton<CountWallsCommand>("Count walls");
    }
}
```

The panel/button calls above follow the Toolkit and Extensions READMEs; check the current
README for exact overloads (icons, tooltips, shortcuts).

Also in the Toolkit: `AsyncExternalCommand`, `AsyncExternalApplication`,
`ExternalDBApplication`, typed and async **external events** (`ExternalEvent<T>`,
`AsyncExternalEvent`, `AsyncRequestExternalEvent<TResult>`) for calling the API from
modeless windows, `RevitContext` (`ActiveDocument`, dialog and failure suppression scopes),
`SelectionConfiguration` for pick filters, `DockablePaneProvider`, `FamilyLoadOptions`,
`ResolveHelper` for assembly resolution.

**Threading rule:** the Revit API may only be called on Revit's thread, inside an API
context (command, event handler, external event). Modeless WPF windows must go through an
external event; never call the API from `Task.Run`.

## 4. Extensions: shorter, safer API code

`Nice3point.Revit.Extensions` adds extension methods, for example:

| Instead of | Write |
|---|---|
| `(Wall)document.GetElement(id)` | `id.ToElement<Wall>(document)` |
| a collector boilerplate | `document.CollectElements().OfClass<Wall>().ToElements()` |
| `UnitUtils.ConvertToInternalUnits(69, UnitTypeId.Millimeters)` | `69d.FromMillimeters()` |
| looping parameters to find one | `element.FindParameter(ParameterTypeId.AllModelUrl)` |
| `Category.GetCategory(document, BuiltInCategory.OST_Walls)` | `BuiltInCategory.OST_Walls.ToCategory(document)` |

## 5. Without the templates: the .addin manifest

Revit loads add-ins from `%AppData%\Autodesk\Revit\Addins\<version>\` (current user) or
the all-users folder, which is `%ProgramData%\Autodesk\Revit\Addins\<version>\` up to
Revit 2026 and `C:\Program Files\Autodesk\Revit\Addins\<version>\` from Revit 2027
(table in [deployment.md](deployment.md)), through a manifest:

```xml
<?xml version="1.0" encoding="utf-8"?>
<RevitAddIns>
  <AddIn Type="Application">
    <Name>MyAddin</Name>
    <Assembly>MyAddin\MyAddin.dll</Assembly>
    <AddInId>3c2b6f9e-1d1a-4c47-9b1e-6a1f0f1b2c3d</AddInId>
    <FullClassName>MyAddin.Application</FullClassName>
    <VendorId>ACME</VendorId>
    <VendorDescription>ACME Engineering</VendorDescription>
  </AddIn>
</RevitAddIns>
```

Generate a new GUID per add-in and never reuse it. `Type="Command"` with `<Text>` registers
a single command under External Tools instead of an application.

## Checklist for a new add-in

1. Template, SDK and package versions pinned; configurations for every supported Revit version.
2. Pure logic in a separate project with unit tests; Revit tests in a *Revit Test* project.
3. Ribbon buttons have 16/32 px icons, tooltips and a help link.
4. Code passes the checklist in [SKILL.md](../SKILL.md) (units, parameters, transactions, threading).
5. Modeless UI uses external events (Toolkit `ExternalEvent<T>` or `AsyncExternalEvent`).
6. Build for each version and launch Revit from the IDE (`LaunchRevit`) before release;
   during development reload commands with RevitAddInManager instead of restarting Revit
   (see [testing.md](testing.md)).
7. Ship with an installer: `.msi` with WixSharp (generated by the Solution template) or WiX,
   setup `.exe` with Inno Setup ([https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/revit-api/assets/RevitAddin.iss)) or
   NSIS, or an Autodesk `.bundle`. Free options, licences and steps:
   [references/deployment.md](deployment.md).

Explore the API with [lookup.md](lookup.md) before writing code, and test it with the
[testing.md](testing.md).

Sources: Nice3point RevitTemplates README and wiki (Templates, MsBuild Sdk), RevitToolkit,
RevitExtensions and RevitApi READMEs, read December 2026. Template and SDK details change
with releases: confirm against the current wiki.
