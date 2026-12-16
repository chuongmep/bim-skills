---
name: revit-testing
description: Sets up and writes automated tests for Revit add-ins - pure unit tests for logic separated from the Revit API, and integration tests that run inside Revit with Nice3point.TUnit.Revit (RevitUnit, TUnit-based) as the standard framework, and migration notes for suites written with ricaun.RevitTest, RevitXunit.TestAdapter, Geberit Revit.TestRunner or RevitTestLibrary. Also covers fast manual testing with RevitAddInManager (reload DLLs without restarting Revit). Use when the user asks how to unit test a Revit add-in, how to reload or debug an add-in without restarting Revit, test Revit API code, run tests inside Revit, set up a Revit test project or CI for Revit, or compares Revit test frameworks.
---

# Revit testing

Revit API objects only exist inside a running, licensed Revit. So a Revit add-in has
two kinds of tests, and most of the value comes from keeping the first kind large:

| Layer | What it tests | Needs Revit | Runs on |
|---|---|---|---|
| **Unit** | Your logic: naming rules, geometry maths on your own types, parsing, mapping, validation | No | Any machine, any CI |
| **Integration (in Revit)** | Code that calls the Revit API: collectors, transactions, parameters, families, exports | Yes, licensed, same version as the build | Developer machine or a self-hosted Windows runner with Revit |

## 1. Design for testability first

* Put logic behind plain C# types (records, interfaces) and keep Revit calls in thin
  adapters. A rule like "door fire rating must match the wall's" becomes a function of two
  strings, testable without Revit.
* Read from Revit once, map to your own DTOs, compute, then write back in one transaction.
* Do not use `UIDocument`/selection in core code; pass `Document` and element ids in.
* Unit-test the pure layer with any framework (TUnit, xUnit, NUnit, MSTest) in a normal
  test project that references no Revit DLLs.

## 2. Manual testing without restarting Revit: RevitAddInManager

Automated tests come first, but while writing a command you also run it by hand many
times. **RevitAddInManager** (<https://github.com/chuongmep/RevitAddInManager>, MIT, Revit
2019-2027) loads your add-in DLL into a running Revit and reloads it after each build, so
you do not close and reopen Revit for every change.

* Install: the `.msi` from the latest GitHub release (if Windows SmartScreen blocks it,
  download the zip from the release, extract it and run the `.msi` inside).
* Commands: *Add-in Manager (Manual)*, *(ReadOnly)* and *(Faceless)* to load and run
  `IExternalCommand` classes from a DLL; **F5** reloads the latest build, **Enter** runs the
  selected command.
* Debug/Trace window: `Debug.WriteLine`/`Trace.WriteLine` output shown in a Revit dock
  panel, with history and colours; a quick way to inspect values during manual tests.
* Startup manager: enable or disable installed add-ins (isolate conflicts while testing),
  create a `.addin` quickly, clear the cache in the temp folder.
* BIP Checker / BIP Compare: list and compare built-in parameter values of elements.

Use it for the edit-build-run loop and for exploratory testing; then capture what you
verified as a `Nice3point.TUnit.Revit` test so it runs again on every change. Reloading
targets commands: ribbon and other `OnStartup` code of your real add-in runs when Revit
starts, so check those changes with a normal restart before release.

## 3. Integration tests with Nice3point.TUnit.Revit (the standard here)

Repository: <https://github.com/Nice3point/RevitUnit>. Package: `Nice3point.TUnit.Revit`,
built on [TUnit](https://tunit.dev/) (source-generated, async tests). It fits best with the
Nice3point add-in stack (see the `revit-addin-scaffold` skill).

**Create the project.** The easiest way is the *Revit Test* template from
`Nice3point.Revit.Templates`:

```bash
dotnet new install Nice3point.Revit.Templates
dotnet new list revit            # shows the exact short names of the installed templates
```

The package is compiled per Revit version; reference it with the version property:

```xml
<PackageReference Include="Nice3point.TUnit.Revit" Version="$(RevitVersion).*"/>
```

**Write tests** by deriving from the base classes:

* `RevitApiTest`: every test and hook of the class runs in Revit's single-threaded API
  context; the inherited `Application` property gives the Revit `Application`.
* `RevitApiUiTest`: also exposes `UiApplication` for UI-level tests (opening and activating documents).

See [templates/WallTests.cs](templates/WallTests.cs) for a complete example: create a
fresh document per test in `[Before(Test)]`, seed it in a transaction, assert, close it
without saving in `[After(Test)]`.

**Configure Revit** with assembly attributes from `Nice3point.Revit.Injector.Attributes`
([templates/TestsConfiguration.cs](templates/TestsConfiguration.cs)):

| Attribute | Default | Use |
|---|---|---|
| `RevitLanguage("ENU")` | English (United States) | Language name, code or `LanguageType` |
| `RevitInstallationPath(@"D:\Autodesk\Revit 2026")` | `C:\Program Files\Autodesk\Revit {version}` | Non-standard install or preview builds |
| `RevitClient(Id = ..., Name = ..., VendorId = ...)` | random add-in id | Needed when code uses Extensible Storage: `VendorId` must match the schema vendor |

**Run** from the test project folder, choosing the configuration for the Revit version
(the configuration name carries the version, for example `Release.R26`):

```bash
dotnet run -c "Release.R26"      # preferred by the library's README
dotnet test -c "Release.R26"
```

In Rider, enable *Settings > Build, Execution, Deployment > Unit Testing > Testing Platform >
Testing Platform support*. A licensed Revit of the matching version must be installed.

**Parallelism.** API tests run in Revit's API context; UI tests run one at a time. Put
tests that must not overlap in one queue with `[ParallelLimiter<RevitParallelLimit>]`.
For assertions, timeouts, data-driven tests and hooks, use the TUnit documentation.

## 4. Why this framework (and not the others)

**Use Nice3point.TUnit.Revit for every new Revit test project.** It is the project's
standard: one stack with the Nice3point templates, SDK and packages (same `RevitVersion`
switch, same configurations), modern .NET, async TUnit tests, and it is maintained by the
maintainer of RevitLookup.

Only reach for another framework when you inherit an existing suite: see
[references/alternatives.md](references/alternatives.md) for ricaun.RevitTest,
RevitXunit.TestAdapter, Geberit Revit.TestRunner, RevitTestLibrary and the legacy Dynamo
RevitTestFramework, and how to migrate from them.

## 5. What to test in Revit

* Collectors return the right elements (category, class, level filters) on a seeded document.
* Transactions commit, roll back on failure, and leave no warnings you did not expect
  (`document.GetWarnings()`).
* Parameter read/write with units: compare in internal units with a tolerance (rules in
  `revit-api-csharp`).
* Regression models: keep a small, anonymised `.rvt` per feature in the repo (Git LFS)
  and open it in UI tests. Never commit client models.
* One assertion focus per test; tests must not depend on order or on each other's documents.

## 6. CI

* GitHub-hosted runners have no Revit. Use a **self-hosted Windows runner** with Revit
  installed and signed in (Revit needs a licence; an Autodesk account is required on the
  machine), or run integration tests nightly on a build machine.
* Run the pure unit tests on every push on hosted runners; run Revit tests on the
  self-hosted runner, one Revit version per job (`-c Release.R25`, `-c Release.R26`, ...).
* Publish test results (TRX/NUnit XML) and keep the Revit journal files as artifacts
  when a test fails.

## Pitfalls

* Version mismatch between the referenced Revit packages/configuration and the installed
  Revit is the most common failure. Check the configuration name first.
* Do not keep `Document` instances between tests; close documents in `[After(Test)]`.
* Modal dialogs (missing links, upgrade prompts) block automated runs. Use clean seed
  files saved in the target Revit version.
* Tests that pass in one Revit language can fail in another when they match on localised
  names; match on `BuiltInCategory`, `BuiltInParameter` and `ForgeTypeId` instead, and pin
  `RevitLanguage` for the rest.

Sources: Nice3point/RevitUnit README; chuongmep/RevitAddInManager README and wiki; ricaun-io/RevitTest README; Geberit Revit.TestRunner
README; NeVeSpl/RevitTestLibrary README; RevitXunit.TestAdapter NuGet page; DynamoDS
RevitTestFramework README (all read December 2026). APIs evolve: check the current README
before relying on a detail.
