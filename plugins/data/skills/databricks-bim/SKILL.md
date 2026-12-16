---
name: databricks-bim
description: Runs BIM data pipelines on Databricks - landing IFC files and exports in Unity Catalog volumes, parsing IFC with IfcOpenShell on a cluster, bronze/silver/gold Delta tables for elements, properties, quantities, issues and clashes across many projects, scheduled jobs, and serving the gold tables to Databricks SQL dashboards and Power BI. Use when the user wants to analyse BIM data across many models or projects, automate model data extraction on a schedule, or build a company-wide BIM data platform on Databricks. Not for one model on a laptop (sqlite-bim) or report design (powerbi-bim).
---

# Databricks for BIM

Use Databricks when the data outgrows one SQLite file: many projects, many revisions, or
a nightly pipeline. Workspace setup (CLI, authentication, bundles, jobs) is generic
Databricks work, so follow the Databricks documentation or Databricks' own skills for it.
This skill covers the BIM part.

## 1. Layout (Unity Catalog)

```text
catalog  bim
schema   bim.raw      volume /Volumes/bim/raw/models/<project>/<yyyy-mm-dd>/*.ifc
schema   bim.bronze   one row per element, properties as a map (source of truth)
schema   bim.silver   elements, properties, quantities, materials (same columns as sqlite-bim)
schema   bim.gold     completeness, counts, quantities, clash and issue trends per project and date
```

Add `project`, `model`, `revision` and `export_date` columns to every table.
Never overwrite history: append, and keep the latest view in gold.

## 2. Ingest IFC (notebook or job task)

```python
%pip install ifcopenshell
```

```python
import ifcopenshell, ifcopenshell.util.element as eu
from pyspark.sql import Row

def parse(path):
    f = ifcopenshell.open(path)
    for el in f.by_type("IfcElement"):
        st, ty = eu.get_container(el), eu.get_type(el)
        props = {f"{ps}.{k}": str(v) for ps, d in eu.get_psets(el, psets_only=True).items()
                 for k, v in d.items() if k != "id"}
        yield Row(guid=el.GlobalId, ifc_class=el.is_a(), name=el.Name,
                  type_name=ty.Name if ty else None, storey=st.Name if st else None, props=props)

files = [f.path for f in dbutils.fs.ls("/Volumes/bim/raw/models/P001/2026-12-16/")]
rows = [r.asDict() | {"model": p.split("/")[-1]} for p in files for r in parse(p.replace("dbfs:", ""))]
spark.createDataFrame(rows).write.mode("append").saveAsTable("bim.bronze.elements")
```

* Parsing runs on the driver, one file at a time. For many files, distribute the file
  list (`sc.parallelize(files).flatMap(...)`) so the workers have ifcopenshell
  installed. Very large models need a driver with enough memory: IfcOpenShell loads the
  whole file.
* Alternatively, run `ifc_to_sqlite.py --csv` outside Databricks, upload the CSVs to the
  volume, and use `read_files` or Auto Loader. This is simpler, and the schema stays the
  same as `sqlite-bim`.

## 3. Silver and gold

```sql
CREATE OR REPLACE TABLE bim.silver.properties AS
SELECT project, model, export_date, guid, ifc_class,
       split_part(kv.key, '.', 1) AS pset, split_part(kv.key, '.', 2) AS name, kv.value
FROM bim.bronze.elements LATERAL VIEW explode(props) kv AS key, value;

CREATE OR REPLACE TABLE bim.gold.completeness AS
SELECT project, export_date, ifc_class, name AS property,
       count(*) AS filled
FROM bim.silver.properties WHERE value IS NOT NULL AND value <> ''
GROUP BY ALL;
```

Join clash and issue exports (BCF and `bim-skills/issues@1` JSON from the clash and
QA skills, or ACC Data Connector CSVs) into `silver.issues` with the same `project`
and `guid` keys.

## 4. Operate

* Schedule one job: ingest, then silver, then gold. Trigger it on new files in the volume
  or run it nightly.
* Add data quality checks (expectations or simple `assert` queries): the element count
  is not zero, GUIDs are unique per model and revision, and the units are recorded.
* Serve gold tables to Databricks SQL dashboards or Power BI (`powerbi-bim`) through a
  SQL warehouse. Grant access per project with Unity Catalog permissions.
* Model files can be confidential: keep them in a volume with restricted grants, and
  do not copy them to notebooks' local storage longer than needed.

## Units

* Normalise all length, area and volume columns to SI in the silver layer and keep the
  source unit and factor as columns for audit.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
