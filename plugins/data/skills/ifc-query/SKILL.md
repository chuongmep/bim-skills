---
name: ifc-query
description: Reads and queries IFC (.ifc) models with IfcOpenShell - model summary (schema, units, storeys, element counts), selecting elements by class, property, type, storey or name, extracting properties and quantities to tables, CSV or JSON, and grouping counts. Use when the user asks what is in an IFC file, how many doors/walls are on a level, which elements lack a property, to export element data or a schedule from IFC, or to inspect an element by GlobalId. Also covers the faster ifcnext and IFClite engines, CLIs and MCP servers.
---

# IFC query

Two scripts cover most questions. Run them from this skill folder with `uv run` (it
installs IfcOpenShell on first use), or with `python` if `ifcopenshell` is installed.

## 1. Always start with a summary

```bash
uv run scripts/ifc_summary.py model.ifc            # human-readable
uv run scripts/ifc_summary.py model.ifc --format json
```

It reports schema, authoring tool, units (and the scale to metres), georeferencing,
the spatial tree with element counts per storey, counts by class, and the most used
property sets. Read it before answering anything: it tells you which classes and Psets
actually exist, so your queries use real names.

## 2. Select and tabulate with `ifc_query.py`

```bash
uv run scripts/ifc_query.py model.ifc "<selector>" [-c COLUMN ...] [--count] [--group-by QUERY]
                                       [--format table|csv|json] [-o file] [--limit N]
```

Selector syntax (IfcOpenShell selector, verified on 0.8):

| Goal | Selector |
|---|---|
| All walls | `IfcWall` |
| Several classes | `IfcWall, IfcColumn` (classes listed together are combined) |
| Union of different filters | `IfcWall, Name=/WAL-EXT.*/ + IfcColumn` (`+` joins independent filter groups) |
| All physical elements | `IfcElement` |
| Exclude a class | `IfcElement, ! IfcWall` |
| By attribute | `IfcWall, Name=Wall` |
| Regex | `IfcWall, Name=/WAL-EXT-.*/` |
| By property | `IfcWall, Pset_WallCommon.IsExternal=TRUE` |
| Property missing | `IfcWall, Pset_WallCommon.FireRating=NULL` |
| On a storey | `IfcElement, location="Level 1"` |
| By type name | `IfcElement, type=WAL-EXT-200` |
| By material / classification | `IfcElement, material=Concrete` / `IfcElement, classification=EF_25_10` |
| By GlobalId | `0VA39624vBIxhRAWxx_WMZ` (a bare GlobalId selects that element) |

Quote values containing spaces with double quotes, and wrap the whole selector in single
quotes in bash (`'IfcElement, location="Level 1"'`).

Columns (`-c`) are value queries: `Name`, `GlobalId`, `Tag`, `PredefinedType`, `ObjectType`,
`Pset_WallCommon.FireRating`, `Qto_WallBaseQuantities.NetVolume`, `type.Name`,
`storey.Name`, `container.Name`, `material.Name`, `class`, `id`. Unknown columns give an
empty cell, not an error, so check spelling against the summary.

### Recipes

```bash
# How many of each class, per storey
uv run scripts/ifc_query.py model.ifc "IfcElement" --group-by storey.Name
uv run scripts/ifc_query.py model.ifc 'IfcElement, location="Level 1"' --group-by class

# Door schedule to CSV
uv run scripts/ifc_query.py model.ifc "IfcDoor" -c Name -c type.Name -c storey.Name \
    -c Pset_DoorCommon.FireRating -c Qto_DoorBaseQuantities.Width --format csv -o doors.csv

# Which walls are missing a fire rating?
uv run scripts/ifc_query.py model.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" -c GlobalId -c Name

# Volume of concrete in slabs (sum the column in the CSV)
uv run scripts/ifc_query.py model.ifc "IfcSlab" -c Name -c Qto_SlabBaseQuantities.NetVolume --format csv
```

## 3. Going further in Python

For logic the CLI cannot express, write a short script:

```python
import ifcopenshell, ifcopenshell.util.element as E, ifcopenshell.util.selector as S
model = ifcopenshell.open("model.ifc")
for wall in S.filter_elements(model, "IfcWall"):
    psets = E.get_psets(wall)                  # merged type + occurrence values
    storey = E.get_container(wall)
    print(wall.GlobalId, wall.Name, storey.Name if storey else None,
          psets.get("Pset_WallCommon", {}).get("FireRating"))
```

Useful helpers: `E.get_type`, `E.get_material`, `E.get_decomposition`,
`E.get_referenced_structures`, `ifcopenshell.util.unit.calculate_unit_scale`,
`ifcopenshell.util.shape` (volumes, areas from geometry via `ifcopenshell.geom`).

## Rules

* Report quantities in SI. Multiply raw lengths by the summary's `unit_scale_to_metre`.
* Large models (>500 MB): open once and run several queries in one Python session rather
  than calling the CLI repeatedly. `--count` and `--group-by` avoid printing huge tables.
* Say which property set a value came from. "Fire rating missing" is ambiguous when a
  model also has authoring-tool Psets.

## 4. Faster engines and MCP servers: ifcnext and IFClite

If an IFC MCP server is connected, use it before running scripts:

* **ifcnext** (`claude mcp add ifcnext -- ifcnext mcp --root ./models`): call
  `ifc_list_models`, then `ifc_info`; use `ifc_count`/`ifc_group` for totals and
  `ifc_elements` for records, with filters like `storey=Level 1` or
  `Pset_WallCommon.IsExternal=true`.
* **IFClite** (`ifc-lite mcp model.ifc`): see `ifc-lite mcp --help` for its tools.

Without MCP, both have CLIs (`ifcnext elements house.ifc -t IfcDoor -g storey`,
`ifc-lite query model.ifc --type IfcWall --json`) that are much faster than Python on large
models. Comparison, install commands and when to choose which:
[references/ifc-engines.md](references/ifc-engines.md).
