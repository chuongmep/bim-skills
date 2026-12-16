---
name: rhino-inside-revit
description: Uses Rhino.Inside.Revit to run Rhino and Grasshopper inside Revit - install and version requirements, the Revit components (Query, Analyze, Modify, Create), element tracking modes, units and tolerances, and the three ways to bring Rhino geometry into Revit (DirectShape, loadable families with subcategories, native walls, floors, columns), plus scripting with the RhinoInside.Revit API. Use when the user wants to push Rhino or Grasshopper geometry into Revit, drive Revit elements parametrically, read Revit data into Grasshopper, or fix duplicated elements and unit problems in Rhino.Inside.Revit. Not for Revit add-in code (revit-api) or general Grasshopper practice (grasshopper).
---

# Rhino.Inside.Revit

## Install

* Requirements: Revit 2018-2027 (current releases need at least Revit 2023.1 or 2024.3),
  and a **licensed** Rhino 7, 8 or 9. For Revit 2027 (.NET 10) you need Rhino 8 SR32 or
  newer.
* Install Rhino first, then the installer from
  <https://www.rhino3d.com/download/rhino.inside-revit/1/latest> (also on Food4Rhino).
* In Revit, choose **Always Load** when asked, then click **Start** on the *Rhino.Inside*
  tab.
* Open source (MIT, `mcneel/rhino.inside-revit`). The current stable version is 1.36
  (December 2026). Check the release notes for the version you install.

## Components

The Grasshopper *Revit* tab has more than 300 components. Their colour shows what they do:

| Type | Does | Transaction |
|---|---|---|
| **Query** | Collects elements (Query Elements, Categories, Warnings...) | No |
| **Analyze** | Reads parameters, geometry and relationships | No |
| **Modify** | Changes parameters, types and geometry of existing elements | Yes |
| **Create** (Add ...) | Creates elements: Add Wall, Add Column, Add DirectShape... | Yes, with tracking |

Components that run a transaction show a dark background while they run. Add a
**Trigger** or a Boolean toggle in front of heavy Modify/Create chains, so Revit only
changes when you mean it to. One transaction on many elements is much faster than many
transactions on single elements, so feed lists, not loops.

## Element tracking (Add components only)

Right-click the centre of the component to choose the mode:

| Mode | Behaviour |
|---|---|
| **Enabled: Update** (default) | Updates the elements it created last time where the API allows; otherwise replaces them |
| **Enabled: Replace** | Deletes and recreates its elements on every run |
| **Disabled** | Creates new elements on every run, which **duplicates** them |

Use the output menu to **Release** elements you want to keep before you change a
definition. Released elements are no longer replaced. Do not copy and paste Add
components between files without checking their tracking.

## Getting geometry into Revit

| Method | Result | Use for |
|---|---|---|
| **DirectShape** (`Add DirectShape`) | Non-parametric geometry in a chosen top-level category | Massing, complex facades, quick coordination. Schedulable by category, but not editable as walls or floors |
| **Loadable family** (New Component Family, Add SubCategory, Save/Load Component Family) | A real family with subcategories and types | Repeated components (panels, fins), where materials and subcategories matter |
| **Native elements** (Add Wall (Curve/Profile), Add Floor/Roof/Column/Beam System, Add Model Element, Add Room) | Revit system elements | Elements that must behave like Revit: hosting, joins, schedules, documentation |

Revit accepts curves, NURBS breps and meshes. Geometry that fails direct conversion
falls back to SAT, which is much slower: simplify or rebuild it. Revit rejects curve
segments under about 1 mm.

## Units and tolerances

Revit always works in feet internally. When the Rhino and Revit units differ, Rhino
prompts to match the Revit display units. The geometry is converted correctly either way.
Set the Rhino tolerance to suit Revit (*Tools > Options > Units*), for example 0.1 mm,
and model close to the Revit internal origin (see `revit-api/references/coordinates.md`).

## Scripting

In a Python or C# script component:

```python
import clr
clr.AddReference("RhinoInside.Revit")
from RhinoInside.Revit import Revit
doc = Revit.ActiveDBDocument        # Autodesk.Revit.DB.Document
# Convert geometry with the extension methods in RhinoInside.Revit.Convert.Geometry
# (ToBrep / ToCurve and the Revit-side converters).
```

The Revit API rules (transactions, units, parameters) are in the `revit-api` skill.

## Checklist

1. Units and tolerance match, and geometry is near the origin.
2. Tracking mode is chosen deliberately, with elements released before experiments.
3. Heavy chains are behind a Trigger, and lists are fed in batches.
4. After a run, check the elements in Revit: category, type, level and parameters,
   using a schedule or the `revit-api` skill (`references/lookup.md`).
5. Note the Rhino.Inside.Revit and Rhino versions with the definition.

Sources: rhino3d.com/inside/revit/1.0 (Getting Started, Grasshopper in Revit, Rhino to
Revit, Scripting API, Release Notes), read December 2026.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
