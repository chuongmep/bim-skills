# Dynamo Python engines by version

One home for the Revit / Civil 3D → Dynamo → Python engine table (`civil3d-api` points
here). Read December 2026; Dynamo ships an update with most Revit updates, so check
Help > About.

| Host | Dynamo | Default engine for new Python nodes | Other engines |
|---|---|---|---|
| Revit / Civil 3D 2023-2024 | 2.13-2.19 | CPython3 | IronPython2 (package) |
| Revit / Civil 3D 2025 | 3.0-3.3 (3.3 from Revit 2025.4) | CPython3 | PythonNet3 Engine package (install on 3.3), IronPython2/3 packages |
| Revit / Civil 3D 2026 | 3.4-3.6 | CPython3 | PythonNet3 Engine package |
| Revit / Civil 3D 2027 | 4.0 (.NET 10) | **PythonNet3** (CPython 3.11 + Python.NET 3) | CPython3 for older graphs |

Sources: Revit 2027 and Civil 3D 2027 What's New ("PythonNet3 as Dynamo's default
Python engine", Dynamo 4.0.2); dynamobim.org "PythonNet3 upgrade: a practical guide";
Dynamo Primer host integration map (secondary; exact minor versions per update vary).

* Existing graphs keep the engine saved in each node; only new nodes get the new default.
* Teams with 2025/2026 and 2027 machines: install the PythonNet3 Engine package on the
  older Dynamo and set every Python node to PythonNet3, so one `.dyn` runs everywhere.

## Migrating CPython3 → PythonNet3

| Change | Fix |
|---|---|
| .NET collections are no longer converted to Python lists | Wrap with `list(...)` before `append`, slicing or `len` on some types |
| Some `IEnumerable` results cannot be indexed (e.g. `ToProtoType()` results) | `list(result)[0]` |
| Enums are not converted to and from `int` | Use the enum member (`WallLocationLine.CoreCenterline`), not `0` |
| Python lists passed to API methods are not converted | `from System.Collections.Generic import List`, then `typed = List[ElementId]()` and `typed.Add(i)` per id |
| `ref`/`out` parameters | The changed values come back as a tuple |
| Subclassing .NET types / interfaces | Call `super().__init__()`; set `__namespace__` on the class |
| Overloads | Resolved more strictly; pass exact types (`float` vs `int`) |

Test each migrated node on a small model, comparing `OUT` with the CPython3 result.
