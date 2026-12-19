---
name: databricks-bim
description: "Builds BIM data platforms on Databricks with the Databricks CLI, Unity Catalog and Lakeflow - CLI profiles, catalogs, schemas and volumes, uploading IFC files and exports with databricks fs cp, a raw/bronze/silver/gold data layer for elements, properties, quantities, issues and clashes across many projects, ETL with an IfcOpenShell parse task, Auto Loader (read_files) and Lakeflow Spark Declarative Pipelines with expectations, deployed and scheduled as a Declarative Automation Bundle (databricks.yml), and serving gold tables to Databricks SQL and Power BI. Use when the data is IFC or BIM model data and the user wants it on Databricks: analysis across many models or projects, scheduled model data extraction, a CLI profile or bundle for BIM data, or a company-wide BIM data platform. Not for Databricks questions without BIM data, one model on a laptop (sqlite-bim), dataframe analysis and charts (bim-data-analysis) or report design (powerbi-bim)."
license: MIT
compatibility: "Needs the Databricks CLI and access to a Databricks workspace with Unity Catalog."
---

# Databricks for BIM

Use Databricks when the data outgrows one SQLite file: many projects, many revisions, or
a nightly pipeline. The work has three parts: the **CLI** to set up and deploy, the
**data layer** in Unity Catalog, and the **ETL** that moves IFC data through it.

## 1. CLI

Install the current Databricks CLI and log in once per workspace with OAuth:

```bash
databricks auth login --host https://<workspace>.cloud.databricks.com --profile bim-dev
databricks auth profiles                       # check which profiles are valid
databricks current-user me --profile bim-dev
```

* Pass `--profile` on every command, or set `DATABRICKS_CONFIG_PROFILE` in the same shell
  line. Keep one profile per workspace (dev, prod); never guess which one to use.
* Unity Catalog commands take **positional** arguments:

```bash
databricks catalogs create bim --profile bim-dev
databricks schemas create raw bim --profile bim-dev            # NAME then CATALOG
databricks schemas create bronze bim --profile bim-dev         # also silver, gold
databricks volumes create bim raw models MANAGED --profile bim-dev
databricks volumes create bim raw exports MANAGED --profile bim-dev
databricks tables list bim gold --profile bim-dev
# repeat for the catalog bim_dev, which the dev target writes to (section 4)
```

* Upload each delivery into its own folder in the volume, named with its date and revision:

```bash
databricks fs cp -r ./P001/C03 dbfs:/Volumes/bim/raw/models/P001/2026-12-16_C03 --profile bim-dev
databricks fs ls dbfs:/Volumes/bim/raw/models/P001 --profile bim-dev
```

* Deploy and run everything else as a bundle (section 4). Do not create jobs and
  pipelines by hand in the UI for anything that runs on a schedule.

## 2. Data layer (Unity Catalog)

```text
catalog  bim          (bim_dev for development, same schemas)
schema   bim.raw      volume /Volumes/bim/raw/models/<project>/<yyyy-mm-dd>_<revision>/*.ifc
                      volume /Volumes/bim/raw/exports/<table>/   parsed rows as Parquet
schema   bim.bronze   streaming tables: rows as parsed, append only (source of truth)
schema   bim.silver   elements, properties, quantities (same core columns as sqlite-bim)
schema   bim.gold     completeness, counts, quantities, clash and issue trends per project and date
```

* Every table carries `project`, `model`, `revision` and `export_date`. The key of an element
  is `(project, model, revision, guid)`.
* Silver uses the names of `sqlite-bim` but leaves out `storey_elevation`, `materials`, `kind` of
  quantities and `num`, `num_si`, `measure_type`, `source` of properties: extend the parse task
  when a report needs them.
* Never overwrite history. Bronze is append-only; gold keeps a `latest` view per project
  next to the history.
* Normalise length, area and volume to SI in silver, and keep the source unit and factor
  as columns for audit.
* Grant per project and per layer: engineers read `gold`, the pipeline owner writes
  `bronze` and `silver`. Model files can be confidential, so keep `raw` restricted.

## 3. ETL

Two steps: a Python task parses new IFC files into Parquet rows, then a Lakeflow Spark
Declarative Pipeline ingests them with Auto Loader and builds silver and gold.

**Parse (job task, Python with `ifcopenshell` in its environment):** one row per element
(properties as a map) to `raw/exports/elements/`, and one row per quantity, converted to SI
with each kind's own unit and keeping `unit`, `raw_value` and `factor`, to
`raw/exports/quantities/`. Code: [references/parse-task.md](references/parse-task.md).

* The sketch parses on the driver, one file at a time; for many files fan out with a
  `for_each_task` (one task per file) or `mapInPandas`, as `parse-task.md` explains.
* Alternative without a parse task: run `ifc_to_sqlite.py --csv` from `sqlite-bim` where
  the models are, and upload the CSVs to `/Volumes/bim/raw/exports/`.

**Pipeline (SQL files in the bundle).** Write `schema.table` without a catalog: it resolves to the
pipeline's catalog, so `dev` never writes to production. The bundle sets `${bim.exports}`.

```sql
CREATE OR REFRESH STREAMING TABLE bronze.elements (
  CONSTRAINT has_guid EXPECT (guid IS NOT NULL) ON VIOLATION DROP ROW
) AS SELECT * FROM STREAM read_files('${bim.exports}/elements/', format => 'parquet');

CREATE OR REFRESH MATERIALIZED VIEW silver.elements AS
SELECT project, model, revision, export_date, guid, ifc_class, name, object_type, predefined_type,
       type_name, storey, container
FROM bronze.elements;

-- split at the first dot only: property names may contain dots
CREATE OR REFRESH MATERIALIZED VIEW silver.properties AS
SELECT project, model, revision, export_date, guid, ifc_class,
       substring(kv.key, 1, instr(kv.key, '.') - 1) AS pset,
       substring(kv.key, instr(kv.key, '.') + 1) AS name, kv.value
FROM bronze.elements LATERAL VIEW explode(props) kv AS key, value;

CREATE OR REFRESH MATERIALIZED VIEW gold.completeness AS
WITH totals AS (
  SELECT project, model, revision, export_date, ifc_class, count(DISTINCT guid) AS elements
  FROM silver.elements GROUP BY ALL),
filled AS (
  SELECT project, model, revision, export_date, ifc_class, pset, name AS property,
         count(DISTINCT CASE WHEN trim(value) <> '' THEN guid END) AS filled  -- keeps 0 % rows
  FROM silver.properties GROUP BY ALL)
SELECT f.*, t.elements, round(100.0 * f.filled / t.elements, 1) AS pct
FROM filled f JOIN totals t USING (project, model, revision, export_date, ifc_class);
```

A property that no element of a class carries has no row: join a list of required properties to
show it as 0 %. Quantities land in `raw/exports/quantities/` and become `bronze.quantities` and
`silver.quantities` the same way (already SI, with `unit`).

* Expectations are the data checks: `guid` not null, one row per `(project, model,
  revision, guid)`, units recorded. Warn by default, `DROP ROW` for bad rows,
  `FAIL UPDATE` when a whole export is unusable.
* Clash and issue exports (BCF and `bim-skills/issues@1` JSON from the clash and QA/QC
  skills, or ACC Data Connector CSVs) land in their own `raw/exports/<table>/` folder and
  become `silver.issues` with the same `project` and `guid` keys.

## 4. Deploy and schedule (bundle)

```bash
databricks bundle init default-python --profile bim-dev   # or start from the layout below
databricks bundle validate --profile bim-dev
databricks bundle deploy -t dev --profile bim-dev
databricks bundle run bim_nightly -t dev --profile bim-dev
```

One job runs the parse task, then refreshes the pipeline, nightly or on new files in the
volume. A complete `databricks.yml` with the job, the pipeline, the environment for
`ifcopenshell` and the dev and prod targets:
[references/bundle-example.md](references/bundle-example.md).

* Develop in the `dev` target. Development mode prefixes job and pipeline names and pauses
  triggers, but does not rename tables or volumes, so the example gives `dev` its own catalog
  ([docs](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes), last verified: 2026-12-19).
* Pin the `ifcopenshell` version in the job environment, the same version the team uses
  locally.

## 5. Serve

* Point Databricks SQL dashboards or Power BI (`powerbi-bim`) at the `gold` tables through
  a SQL warehouse.
* Check a table from the CLI with the SQL Statement Execution API (needs a SQL warehouse
  id from `databricks warehouses list`):

```bash
databricks api post /api/2.0/sql/statements --profile bim-dev --json '{
  "warehouse_id": "<id>", "wait_timeout": "30s",
  "statement": "SELECT * FROM bim.gold.completeness LIMIT 10"}'
```
* Cross-check one gold number per release against the same model in `sqlite-bim`: the parse
  task leaves out the same openings and virtual elements, so element counts must match.

## Units

* Convert quantities in the parse step, each kind with its own unit, with `unit_to_si`
  (in [references/parse-task.md](references/parse-task.md); the rule and its pitfalls
  live in `ifc`).
* Keep `unit`, `raw_value` and `factor` in silver, and add an expectation that `unit` is
  not null for quantities.

## Pitfalls

* `pip install databricks-cli` installs the legacy CLI: no `bundle` commands and a
  different syntax. Install the current Databricks CLI.
* Pipelines use `CREATE OR REFRESH`, not `CREATE OR REPLACE`, and `FROM STREAM
  read_files(...)`: without `STREAM` the table is a one-off batch read that never picks
  up new files.
* Volume paths in `databricks fs` need the `dbfs:` prefix (`dbfs:/Volumes/...`); a bare
  `/Volumes/...` is read as a local path.
* Property names may contain dots: split the `Pset.Name` key at the first dot only, as
  the silver view does.
* IfcOpenShell loads the whole file in memory: size the parse task for the largest model
  and parse one file at a time per worker.

## Limits

* `parse-task.md` is a sketch tested in parts, not as a complete job: run it on one
  project in a dev target before scheduling it.
* No geometry or clash detection on Spark: IfcOpenShell geometry runs per file in Python;
  clash runs belong to `clash-detection`.
* IfcOpenShell cannot run in a SQL warehouse; parsing needs a job (serverless or classic
  compute) with the package in its environment.
* Serverless jobs are billed in DBUs: estimate the cost of a nightly parse of all projects
  before scheduling it.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
