---
name: dynamo
description: "Dynamo for Revit visual programming - graph structure and naming groups, inputs for Dynamo Player, list levels and lacing (@L1, @L2, shortest, longest, cross product), replication, Python nodes (PythonNet3, CPython3, IronPython) with the engine per Revit/Dynamo version and RevitAPI boilerplate, creating elements from Python, transactions and UnwrapElement, units, packages and version pinning, element binding, performance with Freeze, common errors and debugging, and when to move to pyRevit or C#. Use when the user builds, reviews, debugs or hands over a Dynamo graph or a Python node inside Dynamo. Not for pyRevit buttons (pyrevit), compiled add-ins (revit-api), Dynamo for Civil 3D nodes and API (civil3d-api) or Grasshopper (grasshopper)."
license: MIT
compatibility: "Needs Autodesk Revit with Dynamo."
---

# Dynamo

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
* No hard-coded ids, paths or level names; expose them as inputs. Note the Revit, Dynamo
  and package versions with the `.dyn`.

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

Default engine for new nodes: **CPython3** in Dynamo 2.13-3.6 (Revit 2023-2026),
**PythonNet3** in Dynamo 4.0 (Revit and Civil 3D 2027). IronPython2/3 are packages.
Existing nodes keep their engine. Table per host version and the CPython3 → PythonNet3
migration (lists, enums, `List[ElementId]`): [references/python-engines.md](references/python-engines.md).

```python
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import BuiltInParameter
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
from System.Collections import IEnumerable

def id_of(eid):                     # Value from Revit 2024; IntegerValue up to 2025
    value = getattr(eid, "Value", None)
    return value if value is not None else eid.IntegerValue

doc = DocumentManager.Instance.CurrentDBDocument
x = IN[0]                           # one wall, a Python list, or a .NET list (PythonNet3)
items = list(x) if isinstance(x, (list, tuple, IEnumerable)) and not isinstance(x, str) else [x]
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

* Written for CPython3 and PythonNet3 (input may arrive as a .NET list there, see
  [references/python-engines.md](references/python-engines.md)); not yet run in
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

* Pin versions, record them and install the same version on every machine.
* Prefer maintained packages with releases for your Dynamo version; an abandoned one
  breaks on the next Revit upgrade, so replace it with OOTB nodes or Python.

## Running and performance

* **Element binding:** nodes that create elements remember them in the `.dyn`. Re-running
  modifies or replaces the same elements instead of making new ones; running the saved
  graph in another model can behave unexpectedly. Close without saving the binding, or
  rebuild the creation step, when that is not wanted.
* **Freeze** heavy or writing branches while developing; use **Manual** run mode.
* Collect narrowly (category plus level or view); one Python node beats a chain of them.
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

## Pitfalls

* New Python nodes in Dynamo 4.0 (Revit 2027) run PythonNet3, where .NET collections are
  not converted to Python lists and enums are not ints: wrap with `list(...)` and use enum
  members ([references/python-engines.md](references/python-engines.md)).
* Opening your own `Transaction` in a Python node fails or splits the undo: use
  `TransactionManager.Instance.EnsureInTransaction`.
* An API element returned without `ToDSType()` is not a Dynamo element: downstream Revit
  nodes and element binding do not work on it.
* Lacing *Shortest* (the default) drops the extra items of the longer list without a
  warning: compare `List.Count` before and after.
* Element binding saved in the `.dyn` can modify or replace elements when the graph runs in
  another model: clear it or rebuild the creation step (Running and performance).

## Resources

Official docs, Python nodes, Zero-Touch (C#) guides and repos, DesignScript, packages,
launchers and courses: [references/resources.md](references/resources.md).
