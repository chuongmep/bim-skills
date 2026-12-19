---
name: dynamo
description: "Dynamo for Revit visual programming - graph structure and naming groups, inputs for Dynamo Player, list levels and lacing (@L1, @L2, shortest, longest, cross product), replication, Python nodes (PythonNet3, CPython3, IronPython) with the engine per Revit/Dynamo version and RevitAPI boilerplate, creating elements from Python, transactions and UnwrapElement, units, packages and version pinning, element binding, performance with Freeze, common errors and debugging, a graph inspection script that checks engines, packages and Revit 2027 readiness, and when to move to pyRevit or C#. Use when the user builds, reviews, debugs, upgrades or hands over a Dynamo graph (.dyn) or a Python node inside Dynamo. Not for pyRevit buttons (pyrevit), compiled add-ins (revit-api), Dynamo for Civil 3D nodes and API (civil3d-api) or Grasshopper (grasshopper)."
license: MIT
compatibility: "Needs Autodesk Revit with Dynamo to run graphs; dyn_inspect.py needs uv and Python 3.10+ only."
---

# Dynamo

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Dynamo ships with Revit (Manage > Dynamo); **Dynamo Sandbox** runs without a host and
has no Revit nodes. Dynamo for Civil 3D: see `civil3d-api`. Check the Dynamo version
(Help > About) first: it decides the Python engine and package compatibility.

## Graph structure

* Left to right: **Inputs > Collect > Process > Write > Report**, one titled group each.
* Mark nodes **Is Input** / **Is Output** (right-click) with clear names so they appear
  in **Dynamo Player**, the runner for end users.
* **Remember** (`Data.Remember`) keeps a value (a selection, a read file) cached in the
  `.dyn` between runs. It is in the core library from the Dynamo 3.x that ships with
  Revit 2025 (Revit 2025 What's New); earlier it came with the Generative Design package.
* No hard-coded ids, paths or level names; expose them as inputs. Note the versions in a
  Note node at the top left: `Revit 2026.5 | Dynamo 3.6 | Clockwork 2.6.0 | PythonNet3 |
  author, date`.

## Inspect a graph without opening it

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/dynamo/scripts/dyn_inspect.py "Place doors.dyn" --target 2027
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/dynamo/scripts/dyn_inspect.py graphs/ --target 2026 --format issues > dynamo.issues.json
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/dynamo/scripts/dyn_inspect.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/programming/skills/dynamo/scripts/dyn_inspect.py) (pass custom nodes, `.dyf`, too) lists the
saved Dynamo version, every Python node and its engine, packages and versions, Player inputs and
stored bindings, and flags engines missing in the target year's Dynamo (for 2027 also CPython3),
`.IntegerValue` without a fallback, hard-coded paths and ids, and Dynamo 1.x XML graphs. Exit 1
when a major finding blocks the target year. Run it before an upgrade and before handing graphs
over; then open the graph in the target Revit, because it cannot run the code or check package
builds.

## Lists, lacing and replication

| Tool | Effect |
|---|---|
| Lacing **Auto** / **Shortest** | Pairs items until the shorter list ends (default) |
| Lacing **Longest** | Repeats the last item of the shorter list |
| Lacing **Cross product** | Every combination; output is one level deeper |
| List level `@L1`, `@L2` | Run on items at that depth (arrow on the input port); Keep list structure keeps nesting |

Replication: a node expecting one item runs once per item of a list. Most "wrong count"
bugs are lacing or level bugs; check `List.Count` and Watch nodes on a small test set.

## Python nodes

Default engine for new nodes: **CPython3** in Dynamo 2.13-3.7 (Revit 2023-2026), **PythonNet3**
in Dynamo 4 (Revit and Civil 3D 2027). IronPython2/3 are packages. Dynamo 4 moves CPython3 nodes
to PythonNet3 when it opens a graph (see Packages). Table per host version and the CPython3 →
PythonNet3 migration (lists, enums, `List[ElementId]`):
[references/python-engines.md](references/python-engines.md).

```python
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import BuiltInParameter
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

def id_of(eid):                     # Value from Revit 2024; IntegerValue up to 2025
    value = getattr(eid, "Value", None)
    return value if value is not None else eid.IntegerValue

doc = DocumentManager.Instance.CurrentDBDocument
x = IN[0]                           # one wall, a Python list, or a .NET list (PythonNet3)
items = list(x) if hasattr(x, "__iter__") and not isinstance(x, str) else [x]
walls, mark = UnwrapElement(items), IN[1]                # Dynamo wrappers -> API elements

failed = []
TransactionManager.Instance.EnsureInTransaction(doc)
for w in walls:
    p = w.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)  # not LookupParameter
    if p is None or p.IsReadOnly or not p.Set(mark):
        failed.append([id_of(w.Id), "Comments missing, read-only or not set"])
TransactionManager.Instance.TransactionTaskDone()

OUT = [IN[0], failed]   # a list, not a tuple: the same output on every engine
```

* Written for CPython3 and PythonNet3. `hasattr(x, "__iter__")` treats Python lists and
  .NET collections alike (Python.NET gives every `IEnumerable` `__iter__`; a single Dynamo
  element has none), which avoids `isinstance` against a .NET interface. Not yet run in
  Revit 2027 (unverified): check `OUT` on a small model after switching engines.

* Dynamo manages the transaction; do not open your own `Transaction`.
* Return Dynamo elements (`IN[0]`) or plain data, not raw API elements. Parameter rules
  (built-in or GUID over names, `StorageType`, the `Set` result): `revit-api`.

Create elements and return them as Dynamo elements, so downstream nodes and element
binding work:

```python
clr.AddReference('RevitNodes')
import Revit
clr.ImportExtensions(Revit.Elements)            # adds .ToDSType()
clr.ImportExtensions(Revit.GeometryConversion)  # adds .ToRevitType()
from Autodesk.Revit.DB import Wall
line, level = IN[0].ToRevitType(), UnwrapElement(IN[1])   # Dynamo line -> API Line (RevitNodes)
# ... inside EnsureInTransaction / TransactionTaskDone:
wall = Wall.Create(doc, line, level.Id, False)   # Autodesk.Revit.DB.Wall
OUT = wall.ToDSType(False)   # False: Dynamo owns it, so element binding updates it on re-run
```

## Packages

* Pin versions, record them and install the same version on every machine, per Dynamo
  major version: Dynamo 4.x warns when you download a package published from Dynamo
  before 4.0. It may still work (the warning is a caution, not a block), but those builds
  target .NET 8: prefer a 4.x build and test the graph (Dynamo developer primer,
  "Updating your packages for Dynamo 4.x"; last verified: 2026-12-17).
* Dynamo 4 (Revit and Civil 3D 2027) has no CPython3 engine: when it opens a graph it moves
  every CPython3 node, also inside custom nodes, to PythonNet3, shows how many were changed
  and saves a copy of the original. IronPython nodes are not migrated: they need the
  IronPython package or a switch by hand. Run the opened graph on a small model and compare
  `OUT` with the old result before you save over a copy that older Revit versions share.
* Prefer maintained packages with releases for your Dynamo version; an abandoned one
  breaks on the next Revit upgrade, so replace it with OOTB nodes or Python.

## Running and performance

* **Element binding:** nodes that create elements remember them in the `.dyn`. Re-running
  modifies or replaces the same elements instead of making new ones; running the saved
  graph in another model can behave unexpectedly. Close without saving the binding, or
  rebuild the creation step, when that is not wanted.
* **Freeze** heavy or writing branches while developing; use **Manual** run mode.
* Collect narrowly (category plus level or view); one Python node beats a chain of them.
  Rule of thumb: above about 10k elements, replace chains of OOTB nodes with one Python
  node that uses a `FilteredElementCollector`, and avoid Watch nodes on large lists (they
  slow the UI).
* Test on a detached copy before running on the live model.

## Debugging

| Symptom | Cause |
|---|---|
| Yellow node, "Dereferencing a non-pointer" | Null in the list; filter nulls (`List.FilterByBoolMask`) |
| Yellow node, wrong type | Passing a Dynamo wrapper to the API (missing `UnwrapElement`) or a list where an item is expected |
| Output count wrong | Lacing or list level |
| "Unable to find package" / red node | Missing or wrong package version |
| Values off by 304.8 | Feet vs millimetres (see Units) |

## When to move on

* Repeated tool for many users, with UI and settings: `pyrevit`.
* Events, updaters, large models, tests and installers: C# (`revit-api`).

## Units

* Revit API values in Python nodes are in internal units (feet, radians); Dynamo nodes
  show values in the project's display units. Convert in Python with `UnitUtils`; see
  `references/units.md` in the `revit-api` skill.
* General unit rules (SI output, unit scales): `ifc`.

## Limits

* Dynamo for Revit runs only inside an open Revit session, on one model at a time.
  Dynamo Player does not batch over many models: unattended batches need pyRevit
  `pyrevit run` (see `pyrevit`), a journal-driven Revit, or a C# add-in; the Automation
  API (`aps-api`) runs add-ins, and running `.dyn` graphs there is not an official engine
  feature (unverified: check the current Automation API engine list).
* Element binding is per user and per model file: it is not reliable when several users
  of a workshared model run the same graph.
* Python nodes have no debugger: test logic on small inputs and return intermediate
  values through `OUT`.

## Pitfalls

* Opening your own `Transaction` in a Python node fails or splits the undo: use
  `TransactionManager.Instance.EnsureInTransaction`.
* An API element returned without `ToDSType()` is not a Dynamo element: downstream Revit
  nodes and element binding do not work on it.
* Lacing *Shortest* (the default) drops the extra items of the longer list without a
  warning: compare `List.Count` before and after.

## Resources

Official docs, Python nodes, Zero-Touch (C#) guides and repos, DesignScript, packages,
launchers and courses: [references/resources.md](references/resources.md).
