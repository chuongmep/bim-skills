---
name: dynamo
description: Dynamo for Revit visual programming (with notes for Dynamo Sandbox and Civil 3D) - graph structure and naming groups, inputs for Dynamo Player, list levels and lacing (@L1, @L2, shortest, longest, cross product), replication, Python nodes (CPython3 vs IronPython2) with RevitAPI boilerplate, transactions and UnwrapElement, units, packages and version pinning, element binding, performance with Freeze, common errors and debugging, and when to move to pyRevit or C#. Use when the user builds, reviews, debugs or hands over a Dynamo graph or a Python node inside Dynamo. Not for pyRevit buttons (pyrevit), compiled add-ins (revit-api) or Grasshopper (grasshopper).
---

# Dynamo

Dynamo ships with Revit (Manage > Dynamo) and Civil 3D; **Dynamo Sandbox** runs without a
host. Node libraries differ per host. Check the Dynamo version (Help > About) first: it
decides the Python engine and package compatibility.

## Graph structure

* Left to right: **Inputs > Collect > Process > Write > Report**, one titled group each.
* Mark nodes **Is Input** / **Is Output** (right-click) with clear names so they appear
  in **Dynamo Player**, the runner for end users.
* **Data.Remember** (recent versions; check yours) keeps a value (a selection, a read
  file) between Player runs.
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

Engines: **CPython3** is the default in current Dynamo, **IronPython2** a legacy package;
newer versions may add others (PythonNet3). Check your version; pick it in the node.

```python
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

doc = DocumentManager.Instance.CurrentDBDocument
walls, mark = UnwrapElement(IN[0]), IN[1]   # Dynamo wrappers -> Revit API elements

TransactionManager.Instance.EnsureInTransaction(doc)
for w in walls:
    p = w.LookupParameter("Comments")
    if p and not p.IsReadOnly:
        p.Set(mark)
TransactionManager.Instance.TransactionTaskDone()

OUT = walls
```

* Accept an item or a list: `items = x if isinstance(x, list) else [x]`. Dynamo manages
  the transaction; do not open your own `Transaction`.
* Report failures in `OUT` (element id plus reason). Parameter rules: `revit-api`.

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
* General unit checks: `cad-interop`.

## Resources

Official docs, Python nodes, Zero-Touch (C#) guides and repos, DesignScript, packages,
launchers and courses: [references/resources.md](references/resources.md).
