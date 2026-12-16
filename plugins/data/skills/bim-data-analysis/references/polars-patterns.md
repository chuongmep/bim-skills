# Polars patterns for BIM tables

Tables and columns are the ones `ifc_to_sqlite.py` writes (`sqlite-bim`): `models`,
`elements`, `properties`, `quantities`, `materials`. Checked against Polars 2.2.

## Load

```python
import sqlite3
import polars as pl

con = sqlite3.connect("project.sqlite")
q = lambda sql: pl.read_database(sql, connection=con)  # any DBAPI2 connection works
elements, props, models = (q(f"SELECT * FROM {t}") for t in ("elements", "properties", "models"))
# An empty table comes back with Null-typed columns and later joins fail: give the types
qtos = pl.read_database("SELECT * FROM quantities", connection=con,
                        schema_overrides={"model": pl.String, "guid": pl.String, "qset": pl.String,
                                          "name": pl.String, "value": pl.Float64})

# CSV folder written with --csv: read text columns as text, cast later
props = pl.read_csv("out/properties.csv", infer_schema=False)

# Many exports: write Parquet once, then scan lazily
props.write_parquet("lake/properties/P001_2026-12-16.parquet")
lazy = pl.scan_parquet("lake/properties/*.parquet")
```

Use `scan_*` plus `.collect()` when the data is larger than memory or spread over many
files. Polars pushes filters and column selection into the scan.

## Completeness of one property

```python
walls = elements.filter(pl.col("ifc_class") == "IfcWall").select("model", "guid")
fire = (props.filter((pl.col("pset") == "Pset_WallCommon") & (pl.col("name") == "FireRating"))
             .filter(pl.col("value").str.strip_chars() != "")
             .select("model", "guid").unique())
filled = walls.join(fire, on=["model", "guid"], how="semi").height
print(f"{filled} of {walls.height} walls have FireRating ({100 * filled / walls.height:.0f} %)")
```

Missing walls: `walls.join(fire, on=["model", "guid"], how="anti")`, joined back to
`elements` for names and storeys, is the to-do list for the model author.

## Class by property grid

```python
grid = (props.filter(pl.col("value").str.strip_chars() != "")
             .join(elements.select("model", "guid", "ifc_class"), on=["model", "guid"])
             .with_columns(pl.concat_str("pset", pl.lit("."), "name").alias("property"))
             .group_by("ifc_class", "property").agg(pl.col("guid").n_unique().alias("filled")))
totals = elements.group_by("ifc_class").agg(pl.len().alias("elements"))
grid = grid.join(totals, on="ifc_class").with_columns((100 * pl.col("filled") / pl.col("elements")).round(1).alias("pct"))
wide = grid.pivot(on="property", index="ifc_class", values="pct")  # pivot is unstable in Polars
```

## Quantities in SI units

`quantities.value` is already SI (`sqlite-bim` converts each quantity with the file's own
LENGTHUNIT, AREAUNIT or VOLUMEUNIT). Filter on `unit` so lengths and volumes never mix.
Never derive an area or volume factor from `length_unit_m` (a Revit mm export has m2 and m3).

```python
vol = (qtos.filter((pl.col("name") == "NetVolume") & (pl.col("unit") == "m3"))
           .with_columns(pl.col("value").alias("m3"))
           .join(elements.select("model", "guid", "type_name"), on=["model", "guid"])
           .group_by("type_name").agg(pl.col("m3").sum().round(2), pl.len().alias("n"))
           .sort("m3", descending=True))
```

Check that the `Qto_*` sets exist before you trust a sum. Exporters often leave them out.

## Clash and issue trends

Issues come as `bim-skills/issues@1` JSON from the clash and QA/QC skills. Keep one file
per run, named with its date.

```python
import json
from pathlib import Path

rows = []
for f in sorted(Path("issues").glob("*.json")):
    doc = json.loads(f.read_text(encoding="utf-8"))
    rows += [{"run": doc["generated"][:10], "status": i["status"], "severity": i["severity"],
              "labels": ",".join(i.get("labels", []))} for i in doc["issues"]]
trend = (pl.DataFrame(rows).group_by("run", "status").agg(pl.len().alias("issues")).sort("run"))
```

Plot `trend.to_pandas()` with `sns.lineplot(x="run", y="issues", hue="status")`.

## Version to version

```python
a = pl.read_database("SELECT guid, ifc_class FROM elements", connection=sqlite3.connect("v1.sqlite"))
b = pl.read_database("SELECT guid, ifc_class FROM elements", connection=sqlite3.connect("v2.sqlite"))
removed = a.join(b, on="guid", how="anti")
added = b.join(a, on="guid", how="anti")
```

If `removed` and `added` are both close to the full model, the exporter regenerated
GlobalIds and the diff is meaningless. Check one element you know did not change.

## Hand-off

* To pandas, Seaborn or statsmodels: `.to_pandas()` (needs `pandas` and `pyarrow`).
* To Power BI or Databricks: `write_parquet` or `write_csv`. Keep the column names of
  `sqlite-bim` so `powerbi-bim` and `databricks-bim` read them unchanged.
