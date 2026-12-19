---
name: bim-data-analysis
description: "Analyses BIM data in Python with Polars dataframes and charts it with Matplotlib and Seaborn - element counts by class and storey, property completeness heatmaps and added/removed elements by GlobalId as ready charts, plus Polars patterns for quantity summaries and clash and issue trends - from the SQLite, CSV or Parquet tables that sqlite-bim exports, writing PNG, SVG or PDF charts for reports. Use when the user wants a chart, dataframe or notebook analysis of IFC, BIM model, clash or issue data (Polars, pandas, Jupyter, matplotlib, seaborn). Not for charts of general business data, SQL-only answers (sqlite-bim), reviewing what changed in a revised model (model-diff), Power BI reports (powerbi-bim) or many projects on a cluster (databricks-bim)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# BIM data analysis with Polars, Matplotlib and Seaborn

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Turn model data into numbers and charts on one machine. The input is what `sqlite-bim`
exports (`ifc_to_sqlite.py`): a SQLite file or its `--csv` folder. Polars does the
aggregation; Seaborn and Matplotlib draw the chart.

## 1. Quick charts

Export first (see `sqlite-bim`), then from this skill folder:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bim-data-analysis/scripts/bim_charts.py project.sqlite counts --by storey --out counts.png
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bim-data-analysis/scripts/bim_charts.py project.sqlite completeness --pset Pset_WallCommon --out fill.png
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bim-data-analysis/scripts/bim_charts.py project.sqlite completeness \
    --property Pset_WallCommon.FireRating --class IfcWall --class IfcDoor --format csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/bim-data-analysis/scripts/bim_charts.py v1.sqlite diff --against v2.sqlite --out change.svg
```

| Chart | Shows | Notes |
|---|---|---|
| `counts` | Elements per IFC class, split by `--by storey` or `--by model`, stacked bars | Physical elements only, matching `ifc_summary` (`--all-classes` adds site, storeys, spaces and feature elements such as openings); orphans show as `(no storey)`; with several models storeys are `model: storey` (both models have a "Level 1"), ordered by elevation |
| `completeness` | Heatmap, % of elements per class with a non-empty value | Physical elements only (`--all-classes` adds spatial and feature elements); without `--property`, takes the `--top` most used properties and leaves a cell blank when no element of that class has the property; with `--property`, missing is 0 % |
| `diff` | Elements removed, added and kept per class, by GlobalId | "kept" means the GlobalId exists in both, not that nothing changed; attribute and property changes: `model-diff`. Warns when no GlobalId is shared (exporter regenerated GUIDs) |

The data behind every chart goes to stdout (`--format table|csv|json`), so quote numbers
from there, not from reading the picture. `--model` limits a federated database to one
file stem. The chart is written before the table is printed, and output is UTF-8 on every
console. `completeness` warns on stderr when a `--property` or `--class` is on no element: check
the spelling before reporting 0 %. Exit codes: 0 done, 2 bad input or no matching data.

## 2. Custom analysis

When the question is not one of the charts above, write Polars code against the same
tables. Patterns for loading, completeness, quantities with units, issue trends and diffs:
[references/polars-patterns.md](references/polars-patterns.md).

```python
import sqlite3, polars as pl

con = sqlite3.connect("project.sqlite")
el = pl.read_database("SELECT * FROM elements", connection=con)
print(el.group_by("ifc_class", "storey").agg(pl.len().alias("n")).sort("n", descending=True))
```

Choose the tool:

| Situation | Use |
|---|---|
| One to a few models, interactive | Polars eager (`pl.read_*`) |
| Many exports or files larger than memory | Polars lazy (`pl.scan_parquet`, `pl.scan_csv`), then `.collect()` |
| A library needs pandas (Seaborn, statsmodels) | Aggregate in Polars, then `.to_pandas()` on the small result |
| Questions SQL answers in one query | Stay in SQLite (`sqlite-bim`) |
| Many projects, scheduled, shared tables | `databricks-bim` |

## 3. Charts

Pick the chart by the question with the table in
[references/chart-recipes.md](references/chart-recipes.md), which also holds the rules
(SI unit on the axis, source files and extraction date under the title, fixed 0-100 %
scales, colour-blind-safe colours). Seaborn for statistical charts from a dataframe, plain
Matplotlib for full control of the layout.

## 4. Verify

* Cross-check one number per chart with SQL in `sqlite-bim` (for example the wall count
  per storey).
* Open the image and check that labels are readable and that no category is missing.
* Keep the command or notebook, the model file names and their revisions with the chart.
* Report counts with their denominator ("3 of 4 walls, 75 %"), as in `sqlite-bim`.

## Pitfalls

* Seaborn 0.13 does not accept a Polars DataFrame (`TypeError: Data source must be a
  DataFrame or Mapping`). Convert the small result with `.to_pandas()`, which needs
  `pandas` and `pyarrow`.
* `properties.value` is text and mixes types. Use `num` for numbers and booleans, or cast
  with `strict=False` and count the nulls the cast produced.
* Missing is `null` *and* `""` (after `str.strip_chars()`), and summing a null column in a
  pivot gives `0`, not null. Check `filled` counts before reporting 0 % as a fact.
* A table with no rows (models without `Qto_*` sets) loads with Null-typed columns and
  joins on it fail with `SchemaError`. Pass `schema_overrides` to `pl.read_database`.
* `quantities.value` is already SI (see `sqlite-bim`); filter on `unit` before summing.
  Never cube `models.length_unit_m`: Revit exports mm lengths with m3 volumes.
* Polars `DataFrame.pivot` is marked unstable in the Polars docs: pin the Polars version
  in notebooks other people rerun.
* Storey names repeat across models ("Level 1" in the architectural and the structural
  model). Group by `(model, storey)` or by `storey_elevation`, never by name alone, in a
  federated database.
* Scripts and servers have no display: call `matplotlib.use("Agg")` before `pyplot`, and
  save with `bbox_inches="tight"` so long IFC class names are not cut off.

## Limits

* Charts show what the exporter wrote: a missing Pset looks like empty data, not an error.
* `diff` matches GlobalIds only; it cannot see changed properties or geometry (`model-diff`).
* Quantities are model-based (as modelled and exported), not a bill of quantities measured
  to a method of measurement.
* One machine, in memory: for many projects or scheduled refreshes use `databricks-bim`.

## Resources

Libraries and documentation: [references/resources.md](references/resources.md).
