# Dynamo Python engines by version

One home for the Revit / Civil 3D → Dynamo → Python engine table (`civil3d-api` points
here). Last verified: 2026-12-19; Dynamo ships an update with most Revit updates, so check
Help > About.

| Host | Dynamo | Default engine for new Python nodes | Other engines |
|---|---|---|---|
| Revit / Civil 3D 2023-2024 | 2.13-2.19 | CPython3 | IronPython2 (package) |
| Revit / Civil 3D 2025 | 3.0-3.3 (3.3 from Revit 2025.4) | CPython3 | PythonNet3 Engine package (install on 3.3), IronPython2/3 packages |
| Revit / Civil 3D 2026 | 3.4-3.7 (3.7 in Revit 2026.5) | CPython3 | PythonNet3 Engine package |
| Revit / Civil 3D 2027 | 4.0-4.2 (.NET 10): Revit 4.0, 4.1 from 2027.2, 4.2 from 2027.3; Civil 3D 4.0, 4.1 from 2027.1 | **PythonNet3** (CPython 3.11 + Python.NET 3) | No CPython3; IronPython2/3 packages (no longer maintained by the Dynamo team) |

Sources: Revit 2027 and Civil 3D 2027 What's New ("PythonNet3 as Dynamo's default
Python engine", Dynamo 4.0.2); dynamobim.org "PythonNet3 upgrade: a practical guide" and
the Dynamo 4 post on Python engines; Dynamo Primer
[host integration map](https://primer2.dynamobim.org/a_appendix/host-integration-map)
(exact version per host update).

Dynamo 4.2 (Revit 2027.3) adds DynamoMCP, a built-in MCP server for the open graph
(Technical Preview; Autodesk AEC blog, 2026-11-10).

* Up to Dynamo 3.x a node keeps the engine saved in it; only new nodes get the new default.
* Dynamo 4 moves every CPython3 node, also in custom nodes, to PythonNet3 on opening and
  copies the original file to Dynamo's backup folder. IronPython nodes stay as they are:
  install the matching package, or convert node by node with the Migration Assistant in
  the Python editor.
* Saving the migrated graph changes it for everyone: Dynamo 3.3-3.7 then needs the
  PythonNet3 Engine package, and Dynamo 2.x (Revit 2023-2024) cannot run those nodes. Keep
  a separate copy for 2023-2024.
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
