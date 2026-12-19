# Other Revit test frameworks

The standard in this repository is **Nice3point.TUnit.Revit**. Use this page only to work
with, or migrate away from, an existing suite.

| Framework | Test style | Revit versions (per its docs) | Notes |
|---|---|---|---|
| **ricaun.RevitTest** (`ricaun.RevitTest.TestAdapter`) | NUnit; `UIApplication`/`Application` injected into `[OneTimeSetUp]`/`[SetUp]` | Multi-version; picks the Revit matching the RevitAPI reference, or `[assembly: AssemblyMetadata("NUnit.Version", "2024")]` | Mature, Visual Studio test explorer and debugging; MIT |
| **RevitXunit.TestAdapter** | xUnit `[RevitFact(@"model.rvt")]` with `Document` injected | Revit 2025+ | Installs its add-in on first run, connects over named pipes |
| **Geberit Revit.TestRunner** | NUnit, Revit objects injected by method signature; desktop app and console runner | Revit 2026.5 / 2027+ (current docs) | Console exit codes 0-3 and NUnit XML; marked "under active development"; MIT |
| **RevitTestLibrary.MSTest** | MSTest `[RevitTestMethod]` with `RevitContext` | Revit 2025 only (per docs) | Runs in a Revit instance without other add-ins; Apache-2.0 |
| DynamoDS RevitTestFramework | Journal-driven NUnit runner | Documents Revit 2017-2019 | Legacy; MIT |

All of them need a licensed Revit installed on the machine that runs the tests.

## Migrating a suite to Nice3point.TUnit.Revit

1. Create a *Revit Test* project from `Nice3point.Revit.Templates` next to the old one.
2. Move tests class by class: derive from `RevitApiTest` (or `RevitApiUiTest`) and replace
   injected `UIApplication`/`Document` parameters with the inherited `Application` /
   `UiApplication` and a document opened in `[Before(Test)]`.
3. Map attributes: NUnit `[Test]`/`[SetUp]`/`[TearDown]` and xUnit `[Fact]` become TUnit
   `[Test]`, `[Before(Test)]`, `[After(Test)]`; assertions become awaited `Assert.That(...)`.
4. Run both suites until the new one covers the old, then delete the old project.

Sources: each project's README or NuGet page, read December 2026.
