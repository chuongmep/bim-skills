---
name: sqlite-bim
description: "Turns IFC models into a SQLite database (elements, properties, quantities, materials, one row per value) and answers BIM questions with SQL - counts by class and storey, property completeness, value distributions, cross-model comparison and version-to-version change. Use when the user wants to analyse model data with SQL, build a dataset for Power BI, Databricks or pandas, or compare models or exports in tables. Not for single quick lookups in one model (ifc), dataframe analysis and charts (bim-data-analysis) or rule-based checking (coordination skills)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# SQLite for BIM data

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

SQLite is the hand-off format of this plugin. Power BI (`powerbi-bim`) and Databricks
(`databricks-bim`) both read what this skill produces. For Polars dataframes and charts
(Matplotlib, Seaborn) on these tables, see `bim-data-analysis`.

## 1. Export

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/sqlite-bim/scripts/ifc_to_sqlite.py arch.ifc str.ifc mep.ifc -o project.sqlite
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/data/skills/sqlite-bim/scripts/ifc_to_sqlite.py model.ifc -o model.sqlite --csv out/ --overwrite
```

The output folder is created if missing. An existing SQLite file or CSV set is not
replaced without `--overwrite`, and a failed export leaves the old database in place.

| Table / view | Grain | Key columns |
|---|---|---|
| `models` | One row per file | `model` (the file stem), `schema`, `length_unit_m`, `area_unit_m2`, `volume_unit_m3`, `mass_unit_kg` (factors from the file's own units), `authoring_tool`, `file_timestamp` (IFC header), `file_sha256`, `exported_at` (when this script ran) |
| `elements` | One row per physical element or spatial element (`IfcFeatureElement` such as openings, and `IfcVirtualElement`, are left out; same count as `ifc_summary.py`) | `model, guid`, `ifc_class`, `name`, `type_name`, `storey` (the IfcBuildingStorey, found through spaces and assemblies), `storey_elevation` (m), `container` (direct spatial container, may be a space) |
| `properties` | One row per property value | `pset`, `name`, `value` (text; lists and enumerations joined with `; `, complex properties as `Complex.Sub` rows), `num` (numeric or boolean as 0/1, as stored), `source` (instance/type), `measure_type` (`IfcLengthMeasure`, `IfcLabel` ...), `num_si` (length, area, volume and mass measures in SI) |
| `quantities` | One row per quantity | `qset`, `name`, `value` in SI, `kind` (length/area/volume/mass/time/count), `unit` (m, m2, m3, kg, s), `raw_value` and `factor` as stored in the file |
| `materials` | One row per element and material | `material` |
| `v_counts`, `v_props` | Views | Counts by class and storey; elements joined to properties |

Instance values override type values. `quantities.value` is already SI:
each quantity is converted with its own `Unit`, else the file's unit for its kind (LENGTHUNIT,
AREAUNIT, VOLUMEUNIT, MASSUNIT), never with the length factor squared or cubed. A Revit export in
mm has `length_unit_m = 0.001` but `area_unit_m2 = volume_unit_m3 = 1`.

## 2. Query recipes

```sql
-- Elements per class and storey
SELECT ifc_class, storey, SUM(n) AS n FROM v_counts GROUP BY 1, 2 ORDER BY 1, 2;

-- Completeness of one property, by class (share of elements with a non-empty value)
SELECT e.ifc_class,
       COUNT(*) AS elements,
       SUM(p.value IS NOT NULL AND p.value <> '') AS filled,
       ROUND(100.0 * SUM(p.value IS NOT NULL AND p.value <> '') / COUNT(*), 1) AS pct
FROM elements e
LEFT JOIN properties p ON p.model = e.model AND p.guid = e.guid
     AND p.pset = 'Pset_WallCommon' AND p.name = 'FireRating'
WHERE e.ifc_class = 'IfcWall'
GROUP BY 1;

-- Value distribution
SELECT value, COUNT(*) FROM properties WHERE name = 'FireRating' GROUP BY 1 ORDER BY 2 DESC;

-- Quantity takeoff (value is SI, m3 here)
SELECT e.type_name, SUM(q.value) AS net_volume_m3
FROM quantities q JOIN elements e USING (model, guid)
WHERE q.name = 'NetVolume' GROUP BY 1 ORDER BY 2 DESC;
```

**Version-to-version change:** export two issues to two databases, then:

```sql
ATTACH 'model_v2.sqlite' AS v2;
SELECT 'removed' AS change, guid, ifc_class, name FROM elements
 WHERE guid NOT IN (SELECT guid FROM v2.elements)
UNION ALL
SELECT 'added', guid, ifc_class, name FROM v2.elements
 WHERE guid NOT IN (SELECT guid FROM elements);
```

Changes are tracked by GlobalId. This query only lists added and removed elements; the
method for reviewing a revised model (attribute, property, placement and shape changes)
is `model-diff`.

## 3. Rules

* Make the output reproducible. Keep the export command, and quote `models.file`,
  `file_timestamp` and `file_sha256` in the report: they identify the exact file.
* Report numbers with their unit and their denominator ("312 of 340 walls, 92%").
* Large models: the export runs once, and queries are fast. One SQLite file for a few
  federated models is fine; for tens of millions of rows or many projects, move to
  Parquet/DuckDB or Databricks (`databricks-bim`).

## Units

* `quantities.value` is SI and safe to sum across models; filter on `kind` or `unit` so
  lengths and areas never land in one sum. `raw_value * factor = value`.
* `properties.num` is stored as written, in the property's own unit or the project's: a door
  `Width` property in a mm export is 900. Use `num_si` (filled for length, area, volume and mass measures)
  and filter on `measure_type` before summing; other measure types are not converted.

## Pitfalls

* Authoring tools that regenerate GUIDs on export make every element look removed and
  added in the `ATTACH` query. Check one known unchanged element first.
* Elements that reuse a GlobalId are exported once, with only a warning on stderr. Fix the
  model first (`model-health-check` H03), or counts come out low.
* `properties.value` is text: `MAX`, `SUM` and comparisons on it are string operations.
  Use `num` for numbers and booleans.
* Completeness must treat `''` like `NULL` (the recipe does), and a `LEFT JOIN` filter on
  `pset`/`name` belongs in the `ON` clause: in `WHERE` it drops the elements without a
  value and the result shows 100 %.
* A sum over `quantities` is only as good as the exporter: no `Qto_*` sets gives zero or
  low totals, not an error. Count the rows before quoting a total.

## Limits

* Not exported: geometry and placements, systems and groups, space boundaries,
  classification references, material layer thicknesses (only material names).
* Elements that reuse a GlobalId keep only the first copy (see Pitfalls).
* `num_si` covers length, area, volume and mass measures only; angles, thermal, flow and
  other measures stay in the file's units. It is empty when the property's own unit is not a
  plain unit of that kind.
* The ATTACH diff sees added and removed GlobalIds only, not changed values (`model-diff`).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
