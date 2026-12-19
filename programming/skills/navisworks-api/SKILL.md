---
name: navisworks-api
description: "Programs Autodesk Navisworks Manage and Simulate in C#: the .NET API plug-in types and deployment, the model tree and properties (ModelItem, Search, selection sets), the Clash Detective API (Manage only: create and run tests from search sets, read results, export to issues JSON), the TimeLiner API, out-of-process Automation for nightly NWD builds, and the COM bridge for writing properties. Use when the user writes Navisworks plug-in or automation code (NavisworksApplication, Autodesk.Navisworks.Api), creates or runs clash tests from code, links TimeLiner tasks to model items, extracts properties programmatically, or batch-builds NWD files. Not for running Clash Detective in the UI or converting clash XML reports (navisworks-clash), nor for clash process and triage (clash-detection, clash-triage)."
license: MIT
compatibility: "Needs Navisworks Manage or Simulate on Windows and the .NET SDK to build plug-ins."
---

# Navisworks API

## Choose the tool

| Need | Use |
|---|---|
| Commands, panels and events inside Navisworks | **.NET API plug-in** (`Autodesk.Navisworks.Api.dll`) |
| Clash tests and results | The Clash API (`Autodesk.Navisworks.Clash.dll`) inside a plug-in |
| Open, append, save, export from another program | **Automation API** (`Autodesk.Navisworks.Api.Automation`), runs Navisworks out of process |
| Convert many files to NWC/NWD without code | Batch Utility (`FiletoolsTaskRunner.exe`) with a saved job |
| Write user-defined properties | The COM API through `ComApiBridge` (the .NET API reads properties only) |

## Plug-ins

```csharp
[PluginAttribute("ClashExport", "ABCD", DisplayName = "Clash export")]
[AddInPluginAttribute(AddInLocation.AddIn)]
public class ClashExport : AddInPlugin
{
    public override int Execute(params string[] parameters)
    {
        var doc = Autodesk.Navisworks.Api.Application.ActiveDocument;
        if (doc == null || doc.IsClear) return 0;
        // ... read, then report
        return 0;
    }
}
```

* The developer id (`"ABCD"`) is your registered or chosen 4+ character id. The plug-in
  name plus the id must be unique.
* Other types: `DockPanePlugin` (WinForms or WPF panel), `EventWatcherPlugin` (react to
  document events), `ToolPlugin` (mouse interaction), `CommandHandlerPlugin` (custom
  ribbon from a XAML file).
* **Deploy:** copy to `<Navisworks install>\Plugins\<Name>\<Name>.dll`. The folder name
  must match the DLL name. For several versions, use an autoloader bundle in
  `%APPDATA%\Autodesk\ApplicationPlugins` (folders per host and year:
  `references/deployment.md` in the `revit-api` skill). Plug-ins target **.NET Framework 4.8**
  (Navisworks 2024-2026; 2027 unverified, check the SDK readme and the
  [publisher guidelines](https://aps.autodesk.com/node/3048)), and a binary works only
  in the major release it was built for: one build per release. Table for all Autodesk
  hosts: `references/porting.md` in the `revit-api` skill.
* **Products:** the .NET and Automation APIs work in Manage and Simulate, but **Clash
  Detective, and so the Clash API, is in Manage only**; guard `doc.GetClash()` (null check
  and try/catch) and tell Simulate users the command needs Manage.
  Freedom has no API. Automation starts a licensed Navisworks on the machine that runs the
  job (a build server needs its own licence and installation).

## Model tree and properties

* `doc.Models` are the appended files. `ModelItem` is a node of the tree:
  `DisplayName`, `ClassDisplayName`, `Children`, `Descendants`, `HasGeometry`,
  `BoundingBox()`.
* Properties: `item.PropertyCategories` → `DataProperty` with `DisplayName` and
  `Value` (a `VariantData`). Check the type (`IsDouble`, `IsDisplayString`,
  `IsDoubleLength`...) before converting, and read lengths in the document units
  (`doc.Units`).
* **Find items with Search**, not by walking the whole tree:

  ```csharp
  var search = new Search();
  search.Selection.SelectAll();
  search.SearchConditions.Add(
      SearchCondition.HasPropertyByDisplayName("Element", "Category")
          .EqualValue(VariantData.FromDisplayString("Walls")));
  ModelItemCollection walls = search.FindAll(doc, false);
  ```

* Selection: `doc.CurrentSelection.CopyFrom(items)`. Saved selection and search sets are
  in `doc.SelectionSets`.
* Property names depend on the source format (Revit, IFC, DWG). Look at the Properties
  window first. Display names are localised, so code that must run on a non-English
  Navisworks searches by **internal names**. Show them with Options > Interface >
  Developer > *Show internal property names*, then:

  ```csharp
  // Revit category, language-independent (confirm both names in your model first)
  search.SearchConditions.Add(
      SearchCondition.HasPropertyByName("LcRevitData_Element", "LcRevitPropertyElementCategory")
          .EqualValue(VariantData.FromDisplayString("Walls")));
  ```

  The value can still be localised (a German Revit export says `Wände`); compare against
  the values in your model.

## Clash Detective

* `var clash = doc.GetClash();` → `clash.TestsData.Tests` (each a `ClashTest` with
  `Children` of `ClashResult` or `ClashResultGroup`).
* Create a test from two saved search sets, then run it (tolerance in document units,
  here 10 mm):

  ```csharp
  ModelItemCollection ItemsOf(string setName)
  {
      var set = doc.SelectionSets.RootItem.Children.OfType<SelectionSet>()
          .First(s => s.DisplayName == setName);        // top level only; walk folders if needed
      return set.HasSearch ? set.Search.FindAll(doc, false) : set.ExplicitModelItems;
  }
  var test = new ClashTest { DisplayName = "STR vs MEP", TestType = ClashTestType.Hard,
                             Tolerance = 0.010 * UnitConversion.ScaleFactor(Units.Meters, doc.Units) };
  test.SelectionA.Selection.CopyFrom(ItemsOf("STR"));
  test.SelectionB.Selection.CopyFrom(ItemsOf("MEP"));
  clash.TestsData.TestsAddCopy(test);                    // adds a copy: fetch it back
  var added = clash.TestsData.Tests.OfType<ClashTest>().Last(t => t.DisplayName == "STR vs MEP");
  clash.TestsData.TestsRunTest(added);
  ```

  A test built from items is fixed to those items; re-create it after the search sets change.
* Run tests with `clash.TestsData.TestsRunTest(test)` or `TestsRunAllTests()`. Change
  statuses, names and assignments through the `TestsData.TestsEdit...` methods, never by
  setting copies.
* Read results: `Status`, `DisplayName`, `Distance`, `Center`, `Item1`/`Item2` (leaf
  geometry), `CompositeItem1`/`CompositeItem2` (the object that holds it), `CreatedTime`, and the approval fields. Group with the matrix and triage rules in the
  coordination plugin.
* Export results with a stable key so the next run updates the same BCF topic: code for
  issues@1 JSON (status map, metres, `ClashKey` from the two object GUIDs, since
  `result.Guid` changes when a test is reset) in [references/clash-export.md](references/clash-export.md).
  `Center` is in model coordinates: world metres only if the models were appended in
  shared coordinates. `Distance` is negative for penetrations.

## TimeLiner

`doc.GetTimeliner()` gives the `DocumentTimeliner` (tasks, dates, attached selections).
Code and rules for reading and adding tasks: [references/timeliner.md](references/timeliner.md).

## Automation (out of process)

```csharp
using var app = new NavisworksApplication();   // Autodesk.Navisworks.Api.Automation
app.DisableProgress();
app.OpenFile(@"C:\models\arch.nwc");
app.AppendFile(@"C:\models\str.nwc");
app.AppendFile(@"C:\models\mep.nwc");
app.SaveFile(@"C:\out\federated.nwd");
```

Use it for nightly federation jobs, and run plug-ins in it with `ExecuteAddInPlugin` to
run clash tests and export reports without a user. It starts a full, licensed Navisworks
process: it needs an interactive Windows session (a logged-in build user, scheduled
task "run only when user is logged on"), it cannot run as a Windows service, and several
instances on one machine are unreliable. Run one job at a time.

## Limits

* No API in Freedom; no Clash API in Simulate. The .NET API reads properties only (write
  through the COM bridge) and cannot edit geometry.
* The API is single-threaded: call it from the UI thread only. Long loops freeze the UI:
  use `Application.BeginProgress()`, update it, honour cancel, `EndProgress()`.
* NWD and NWF files saved by a newer release do not open in an older one.
* A plug-in binary works only in the major release it was built for (one build per
  release); Navisworks 2027 runtime not confirmed (unverified).

## Test

* Keep the logic (grouping, naming, report building) in plain classes with unit tests.
* Run the plug-in on a small federated NWD with known clashes, and compare the counts
  with Clash Detective in the UI.

Sources: Navisworks .NET API documentation and the SDK samples (Autodesk). Check member
names and the target framework against the SDK for your Navisworks release.

## Pitfalls

* `TestsAddCopy` and `TaskAddCopy` add copies: fetch the added test or task back, and edit
  through `TestsEdit...` / `TaskEdit`, never by setting properties on what you read.
* Property display names and values are localised: search by internal names on a
  non-English Navisworks.
* A clash test built from items stays fixed to those items: re-create it after the search
  sets change.
* Keying exported clashes on `result.Guid` alone duplicates BCF topics after a test reset:
  hash the object GUIDs (`ClashKey` in `references/clash-export.md`). Looping only over
  `test.Children.OfType<ClashResult>()` misses every grouped clash.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
