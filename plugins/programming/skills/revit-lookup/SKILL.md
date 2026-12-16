---
name: revit-lookup
description: Uses RevitLookup (Lookup Foundation) and Revit Database Explorer (RevitDBExplorer, with its RDQ query language and C# scripting) to inspect elements, parameters, geometry, extensible storage and events in a running Revit session, and turns what they show into correct Revit API code - BuiltInParameter and ForgeTypeId names, class and category, internal units, relationships, FilteredElementCollector queries. Use when the user asks how to find a parameter or property name for the Revit API, what an element really is, why code returns null or a wrong value, how to install RevitLookup or RevitDBExplorer, how to query or bulk-update elements ad hoc, or how to snoop/debug the Revit database without a debugger.
---

# RevitLookup and Revit Database Explorer

RevitLookup lets you browse any Revit object's properties, methods and events at runtime.
Rule of thumb for Revit API work: **look it up in RevitLookup before you write code**. It
answers "which class is this, which parameter holds that value, in which units" in seconds,
and stops guesses like `LookupParameter("Length")` that break in other languages.

Repository: <https://github.com/lookup-foundation/RevitLookup> (MIT). Maintained by the
Lookup Foundation; Roman Karpovich (Nice3point) has been the main maintainer since 2022.
Supported Revit versions (wiki, December 2026): 2021-2027. Older versions (2015-2020)
use the `2023.1.0-EOL` release.

## Install

```powershell
winget search LookupFoundation.RevitLookup
winget install LookupFoundation.RevitLookup.2026                  # one version, current user
winget install LookupFoundation.RevitLookup.2026 --scope machine  # all users
```

Install every supported version at once:

```powershell
winget configure -f https://raw.githubusercontent.com/lookup-foundation/RevitLookup/main/.config/winget/configuration.winget --accept-configuration-agreements
```

Alternatives: the per-version `.msi` from the GitHub releases page (one install per Revit
version), or `AppBundleTool -a https://github.com/lookup-foundation/RevitLookup/releases/latest/download/RevitLookup.bundle.zip -i`.

## What it shows

| Feature | Use it for |
|---|---|
| Snoop selection (shortcut **SS**) | The selected elements: class, category, parameters, geometry, type, host, relationships |
| Member explorer | Properties, methods and events of any object, evaluated on demand. Roots include Application, Document, UIApplication, services, updaters, performance issues |
| Search elements | Find elements by id, unique id or name |
| Event monitor | Which Revit events fire, and in what order (only while the window is open) |
| Revit units | Built-in parameters, built-in categories, Forge units (`SpecTypeId`, `UnitTypeId`) |
| Visualization | Show faces, edges, curves and solids in the model; several windows side by side |
| Modules | The DLLs Revit has loaded (add-in conflicts, version checks) |
| Revit.ini editor | Inspect and edit Revit settings |

Keyboard shortcuts inside RevitLookup:

| Context | Key | Action |
|---|---|---|
| Member | F8 | Evaluate a deferred (on-demand) member |
| Member | Alt+F8 | Evaluate it inside a Revit transaction |
| Element / face / edge / curve / solid | F6 / F7 / F8 | Select / show in model / visualize geometry |
| Parameter | F2 | Edit the value |
| Postable command | Ctrl+X | Execute the command |
| Window | Esc / Shift+Esc | Close this window / all windows |

## From lookup to code

1. **Identify the object.** Snoop the element; note its .NET class (`FamilyInstance`,
   `Wall`, `Duct`), `Category` and `BuiltInCategory`, and whether the value lives on the
   instance or on its type (`GetTypeId()` → snoop the type).
2. **Find the parameter.** Expand `Parameters`. For each one note `Definition` →
   `BuiltInParameter` (if built-in), `GetTypeId()` (ForgeTypeId), `StorageType`,
   `IsShared`/`GUID` for shared parameters.
3. **Write the access by identity** (`BuiltInParameter`, `ParameterTypeId` or the shared
   parameter GUID) and **convert the units**: RevitLookup shows raw internal values (feet,
   radians). The patterns and the full checklist are in the `revit-api-csharp` skill.
4. **Check relationships** before writing collectors: `Host`, `SuperComponent`,
   `GetSubComponentIds()`, `LevelId` vs `Host level`, `GetDependentElements()`,
   group membership, design options, worksets. A null host or an element inside a group
   explains many "my collector misses elements" bugs.
5. **Turn it into a test.** Once you know the expected value, encode it in an
   integration test (see the `revit-testing` skill) so it stays right.

## Debugging with RevitLookup

| Symptom | What to look at |
|---|---|
| Parameter returns null | It is on the type, not the instance; or it is a shared parameter bound to other categories |
| Wrong number | Internal units; or `AsValueString()` vs `AsDouble()` |
| Collector misses elements | Elements are in groups, linked models, design options or are element types |
| Geometry is empty | Wrong `Options` (`DetailLevel`, `IncludeNonVisibleObjects`), or geometry is in a `GeometryInstance` (use `GetInstanceGeometry()`) |
| Event fires twice / not at all | Watch it in the Event monitor |

## Revit Database Explorer (RevitDBExplorer)

<https://github.com/NeVeSpl/RevitDBExplorer> (Apache-2.0) is a second explorer, by
NeVeSpl, in the same family as RevitLookup. Install both: RevitLookup for snooping and
geometry, RevitDBExplorer when you need to **query, compare, script or bulk-edit**.

Install: `RevitDBExplorer.msi` from
<https://github.com/NeVeSpl/RevitDBExplorer/releases/latest/download/RevitDBExplorer.msi>;
the setup covers Revit 2021-2027.

What it adds:

| Feature | Use it for |
|---|---|
| **RDQ** query language | Type a query; it is translated into a `FilteredElementCollector` and can **generate the C# code** for it |
| **RDS** scripting | Ad hoc C#: `SELECT` queries (read-only), `UPDATE` commands and scripts that run in a transaction |
| Compare | Compare members and parameter values of two objects (why does this door behave differently?) |
| ForgeTypeId explorer | Browse `SpecTypeId`, `UnitTypeId`, `GroupTypeId`, `ParameterTypeId` with labels |
| Extensible Storage | All loaded schemas, and every element that has an entity of a schema |
| Event monitor (REM) | Last 30 events; off by default |
| Geometry | Visualise geometry objects, select them in Revit when they have a reference |

RDQ cheat sheet (case-insensitive, fuzzy; separate terms with `,` or `;`):

| Query | Finds |
|---|---|
| `OST_Doors, Level 1` | Doors on Level 1 (bare category and level names are recognised) |
| `Wall, Fire Rating ??` | Walls whose *Fire Rating* parameter exists but is empty |
| `Wall, Fire Rating !!` | Walls with a fire rating value |
| `MySharedParam?!` | Elements that have the parameter `MySharedParam` |
| `Mark = *A1%` | Wildcards at the start/end of a string |
| `Length >= 5000` | Numeric comparison, in UI units (Revit 2022+; Revit 2021 uses internal units) |
| `IFC_GUID = 0$ySXavSvEv9X0_Nhxg76d` | The element with that IFC GlobalId |
| `c:Walls; w:Shell; t:FamilyInstance` | Classifiers: `c:` category, `l:` level, `n:` name, `p:` parameter, `r:` room, `t:` class, `u:` unique id, `w:` workset, `f:` filter, `i:` id |
| `selection` / `visible` / `owned by active view` | Current selection, visible in view, view-specific elements |

Workflow: find the elements with RDQ, check the generated collector code, paste it into
your add-in, then lock the behaviour in with a `revit-testing` integration test.
`UPDATE` commands and scripts modify the model: run them on a copy and check the result
before syncing a workshared model.

## Cautions

* Evaluating members runs Revit API code. **Alt+F8 opens a transaction and can change the
  model**; editing a parameter (F2) and executing postable commands change it too. Do this
  on a copy, not on a live shared model.
* Use RevitLookup on detached or local copies of workshared models when exploring heavy
  documents.
* Ribbon placement and settings can change between releases; if a command is not where
  expected, check the RevitLookup wiki for the installed version.

Sources: RevitLookup README and wiki (Home, Versions, Keyboard shortcuts); RevitDBExplorer README and
documentation (revit-database-querying.md, revit-database-scripting.md); read December 2026.
