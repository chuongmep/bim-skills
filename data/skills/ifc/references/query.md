# IFC query

Two scripts cover most questions. Run them from this skill folder with `uv run` (it
installs the pinned IfcOpenShell 0.8.x on first use). Running them with a plain `python`
skips the pin: on IfcOpenShell 0.9 other code may behave differently (see the `ifc` skill).

## 1. Always start with a summary

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_summary.py model.ifc            # human-readable
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_summary.py model.ifc --format json
```

It reports schema, authoring tool, units (length, area, volume, mass, angle, and the
length scale to metres), georeferencing, the spatial tree with storey elevations in metres
and element counts, counts by class (physical `IfcElement`s; ports, openings and virtual
elements counted apart), the most used property sets, and `flags`: proxies, no `Qto_`
sets, orphans, storeys without elements, tool-named property sets, duplicate GlobalIds, no
georeferencing, IFC2X3, each with a one-line fix. Read it before answering anything: it
tells you which classes and Psets actually exist, so your queries use real names.

## 2. Select and tabulate with `ifc_query.py`

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc "<selector>" [-c COLUMN ...] [--count] [--group-by QUERY]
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

A class name the model's schema does not declare (`IfcWal`, or `IfcAlignment` in an IFC4
file) is an error (exit 2), not an empty result.

Quote values containing spaces with double quotes, and wrap the whole selector in single
quotes in bash (`'IfcElement, location="Level 1"'`).

Columns (`-c`) are value queries: `Name`, `GlobalId`, `Tag`, `PredefinedType`, `ObjectType`,
`Pset_WallCommon.FireRating`, `Qto_WallBaseQuantities.NetVolume`, `type.Name`,
`storey.Name`, `container.Name`, `material.Name`, `class`, `id`. Unknown columns give an
empty cell, not an error, so check spelling against the summary.

### Recipes

```bash
# How many of each class, per storey
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc "IfcElement" --group-by storey.Name
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc 'IfcElement, location="Level 1"' --group-by class

# Door schedule to CSV
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc "IfcDoor" -c Name -c type.Name -c storey.Name \
    -c Pset_DoorCommon.FireRating -c Qto_DoorBaseQuantities.Width --format csv -o doors.csv

# Which walls are missing a fire rating?
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" -c GlobalId -c Name

# Volume of concrete in slabs in m3 (sum the column in the CSV)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/ifc/scripts/ifc_query.py model.ifc "IfcSlab" -c Name -c Qto_SlabBaseQuantities.NetVolume --si --format csv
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

* Report quantities in SI. Pass `--si` so each quantity is converted with its own `Unit`,
  else the project unit of its kind (LENGTHUNIT, AREAUNIT, VOLUMEUNIT): a Revit export has mm lengths but m2 and m3, so never
  square or cube `unit_scale_to_metre`. Raw attribute lengths (placements, `Elevation`)
  are multiplied by `unit_scale_to_metre`.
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
[references/ifc-engines.md](ifc-engines.md).
