---
name: rhino-inside-revit
description: "Uses Rhino.Inside.Revit to run Rhino and Grasshopper inside Revit - install and version requirements, the Revit components (Query, Analyze, Modify, Create), element tracking modes, units and tolerances, and the three ways to bring Rhino geometry into Revit (DirectShape, loadable families with subcategories, native walls, floors, columns), plus scripting with the RhinoInside.Revit API. Use when the user wants to push Rhino or Grasshopper geometry into Revit, drive Revit elements parametrically, read Revit data into Grasshopper, or fix duplicated elements and unit problems in Rhino.Inside.Revit. Not for Revit add-in code (revit-api) or general Grasshopper practice (grasshopper)."
license: MIT
compatibility: "Needs Autodesk Revit and a licensed Rhino 8 (Rhino 9 in the installer, support unconfirmed) with Rhino.Inside.Revit on Windows."
---

# Rhino.Inside.Revit

## Install

* Minimums of **current** releases (last verified: 2026-12-17; the
  [release notes](https://www.rhino3d.com/inside/revit/1.0/reference/release-notes) have
  the latest; latest then: v1.36 hotfix and v1.37 RC2, both 2026-12-08):

  | Need | Minimum |
  |---|---|
  | Rhino | A **licensed** Rhino 8.21 or newer |
  | Revit 2027 (.NET 10) | Rhino.Inside.Revit 1.36 and Rhino 8 SR32 or newer |
  | Revit 2023 / 2024 | 2023.1 / 2024.3 |

* The Getting Started range ("Revit 2018-2027", "Rhino 7, 8 or 9") spans all RiR
  versions; Rhino 7 and Revit 2018-2022 need an older release, so pick it from the release
  notes and test before a project.
* **Rhino 9:** the installer has offered Rhino 9 since v1.33 RC1, but the release notes say
  nothing more about Rhino 9 support (last verified: 2026-12-17). Keep running projects on
  Rhino 8 until the release notes state Rhino 9 support, and test a copy first.
* Install Rhino first, then the installer from
  <https://www.rhino3d.com/download/rhino.inside-revit/1/latest> (also on Food4Rhino).
* In Revit, choose **Always Load** when asked, then click **Start** on the *Rhino.Inside*
  tab.
* Open source (MIT, `mcneel/rhino.inside-revit`). Note the RiR, Rhino (with SR) and Revit
  (with update) versions in the project; re-check the release notes when one changes.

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

**DirectShape cannot** host doors or windows, join with walls, be cut by openings or be
edited as a wall or floor. If anything must host, join or be cut, use native elements.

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
clr.AddReference("RevitAPI")
import RhinoInside.Revit.Convert.Geometry
clr.ImportExtensions(RhinoInside.Revit.Convert.Geometry)   # adds the To... methods
from RhinoInside.Revit import Revit
from Autodesk.Revit import DB
doc = Revit.ActiveDBDocument        # Autodesk.Revit.DB.Document

# Revit -> Rhino (GeometryDecoder): xyz.ToPoint3d(), revit_curve.ToCurve(), solid.ToBrep()
# Rhino -> Revit (GeometryEncoder): pt.ToXYZ(), rhino_curve.ToCurve(), brep.ToSolid()
# Units are converted for you (Revit feet <-> Rhino model units).

if Trigger:                         # Boolean input: change Revit only when asked
    with DB.Transaction(doc, "GH: set comments") as t:
        t.Start()
        # change the Revit document here
        t.Commit()
```

* A script component runs on **every solve**. Without the `Trigger` guard it writes to
  Revit each time an upstream slider moves, and each run is a new undo step.
* Script components get no element tracking: elements they create are not replaced on the
  next run. Prefer the Modify and Add components; script only what they cannot do.
* Pattern from the RiR "Python components" guide (rir-ghpython). The Revit API rules (transactions,
  units, parameters) are in the `revit-api` skill.

## Worksharing

In a workshared model, Modify and Add components fail on elements another user has
borrowed, and created elements go to the active workset. Synchronise first, set the
active workset, and run only on elements you own or can borrow; read the failure list
(Revit warnings) after each run rather than assuming the whole batch applied.

## Checklist

1. Units and tolerance match, and geometry is near the origin.
2. Tracking mode is chosen deliberately, with elements released before experiments.
3. Heavy chains are behind a Trigger, and lists are fed in batches.
4. After a run, check the elements in Revit: category, type, level and parameters,
   using a schedule or the `revit-api` skill (`references/lookup.md`).
5. Note the Rhino.Inside.Revit and Rhino versions with the definition.

Sources: rhino3d.com/inside/revit/1.0 (Getting Started, Grasshopper in Revit, Rhino to
Revit, Python components guide, Release Notes), last verified: 2026-12-17.

## Limits

* Windows only (no macOS), and it needs the Revit UI: no headless or server runs. For
  unattended Grasshopper use Rhino.Compute (`grasshopper`); for Revit automation
  without UI, Design Automation (`aps-api`).
* It does not replace the family editor for complex parametric families (nested,
  formula-driven, with constraints); create the family in Revit and drive its types.
* Element tracking lives in the definition and the Revit document: copying a definition
  to another file or project loses it, and the next run creates new elements.
* Revit 2027 runs on .NET 10, and RiR needs Rhino 8 SR32 or newer for it. Some users
  report the Rhino.Inside tab missing or crashes on Revit 2027 (forum reports, not
  confirmed): update RiR to the latest hotfix before you debug anything else.

## Pitfalls

* Tracking mode *Disabled* creates new Revit elements on every solve, so moving a slider
  duplicates them: keep *Update* or *Replace*, and Release elements you want to keep.
* Script components run on every solve and have no tracking: without a `Trigger` guard
  each slider move writes to Revit and adds an undo step (Scripting).
* Revit rejects curve segments under about 1 mm, and geometry that fails direct
  conversion falls back to slow SAT: simplify or rebuild before sending it.
* Geometry far from the Revit internal origin loses precision: model near the origin.
* A version mismatch (RiR, Rhino SR, Revit update) shows as a failed start, not a clear
  error: compare against the Install table first.
* Sending geometry that must host or join as DirectShape: it looks right but cannot host
  a door or be cut (Getting geometry into Revit).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
