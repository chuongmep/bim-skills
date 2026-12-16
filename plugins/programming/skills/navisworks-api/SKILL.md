---
name: navisworks-api
description: Programs Autodesk Navisworks Manage and Simulate - the .NET API (plug-in types AddInPlugin, DockPanePlugin, EventWatcherPlugin, ToolPlugin; ribbon and deployment folders), the document and model tree (ModelItem, properties, Search with SearchConditions, selection sets), the Clash Detective API (tests, results, groups, statuses, running tests), out-of-process automation and batch conversion to NWC/NWD, and the COM API bridge for writing custom properties. Use when the user writes Navisworks plug-ins, automates clash tests or reports, extracts model properties, or batch-builds NWD files. Not for clash process and rules (coordination plugin).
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
  `%APPDATA%\Autodesk\ApplicationPlugins`. Navisworks plug-ins target .NET Framework;
  check the framework for each release.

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
  window first, and use the internal names where the display names are localised.

## Clash Detective

* `var clash = doc.GetClash();` → `clash.TestsData.Tests` (each a `ClashTest` with
  `Children` of `ClashResult` or `ClashResultGroup`).
* Run tests with `clash.TestsData.TestsRunTest(test)` or `TestsRunAllTests()`. Change
  statuses, names and assignments through the `TestsData.TestsEdit...` methods, never by
  setting copies.
* Read results: `Status`, `DisplayName`, `Distance`, `Center`, `Item1`, `Item2`,
  `CreatedTime`, and the approval fields. Group with the matrix and triage rules in the
  coordination plugin.
* Export the results to BCF or a table for the issue tracker, with the result GUID so the
  next run can be matched.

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
run clash tests and export reports without a user.

## Test

* Keep the logic (grouping, naming, report building) in plain classes with unit tests.
* Run the plug-in on a small federated NWD with known clashes, and compare the counts
  with Clash Detective in the UI.

Sources: Navisworks .NET API documentation and the SDK samples (Autodesk). Check member
names and the target framework against the SDK for your Navisworks release.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
