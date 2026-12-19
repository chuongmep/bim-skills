# Bundle example: nightly BIM ETL

A Declarative Automation Bundle (formerly Databricks Asset Bundle) that deploys the
parse task, the pipeline and the job that chains them. Serverless compute throughout.
Check option names with `databricks bundle validate` and the Databricks bundle docs for
your CLI version before deploying.

## Layout

```text
bim-etl/
  databricks.yml
  resources/
    bim_etl.pipeline.yml
    bim_nightly.job.yml
  src/
    parse_ifc.py              # references/parse-task.md: --catalog/--project, processed-files table
    transformations/
      bronze.sql              # CREATE OR REFRESH STREAMING TABLE ... read_files(...)
      silver.sql              # materialized views with sqlite-bim columns
      gold.sql                # completeness, counts, trends
```

## databricks.yml

```yaml
bundle:
  name: bim-etl

include:
  - resources/*.yml

variables:
  catalog:
    description: Unity Catalog catalog for tables and volumes

targets:
  dev:
    mode: development        # resources prefixed per user, schedules paused
    default: true
    workspace:
      profile: bim-dev
    variables:
      catalog: bim_dev       # development mode does not rename tables: use a separate catalog
  prod:
    mode: production
    workspace:
      profile: bim-prod
    variables:
      catalog: bim
```

## resources/bim_etl.pipeline.yml

```yaml
resources:
  pipelines:
    bim_etl:
      name: bim_etl
      catalog: ${var.catalog}
      schema: silver           # default schema; SQL files write schema.table, never the catalog
      configuration:
        bim.exports: /Volumes/${var.catalog}/raw/exports   # ${bim.exports} in the SQL files
      serverless: true
      continuous: false
      root_path: ../src
      libraries:
        - glob:
            include: ../src/transformations/**
```

## resources/bim_nightly.job.yml

```yaml
resources:
  jobs:
    bim_nightly:
      name: bim_nightly
      trigger:
        pause_status: UNPAUSED
        file_arrival:                         # run when new models land
          url: /Volumes/${var.catalog}/raw/models/P001/
          min_time_between_triggers_seconds: 3600
          wait_after_last_change_seconds: 600 # let a whole upload finish first
      tasks:
        - task_key: parse_ifc
          environment_key: ifc
          spark_python_task:
            python_file: ../src/parse_ifc.py
            parameters: ["--project", "P001", "--catalog", "${var.catalog}"]
        - task_key: refresh_pipeline
          depends_on:
            - task_key: parse_ifc
          pipeline_task:
            pipeline_id: ${resources.pipelines.bim_etl.id}
      environments:
        - environment_key: ifc
          spec:
            environment_version: "6"            # Python 3.12; latest on 2026-12-17 (versions 1-6 listed)
            dependencies:
              - ifcopenshell==0.8.5             # same version as the team uses locally (<0.9)
```

The revision is not a job parameter: it comes from the delivery folder name
(`2026-12-16_C03`), so each delivery gets its own label. For more projects, add a job per
project or a `for_each_task` over the project codes, and widen the trigger `url`.

For a fixed time instead of file arrival, replace `trigger` with
`schedule: {quartz_cron_expression: "0 0 2 * * ?", timezone_id: "UTC"}`.

## Commands

```bash
databricks bundle validate --profile bim-dev
databricks bundle deploy -t dev --profile bim-dev
databricks bundle run bim_nightly -t dev --profile bim-dev
databricks bundle deploy -t prod --profile bim-prod      # after review
```

## Checks before prod

* The parse task skips files listed in `raw.processed_files` (see
  `references/parse-task.md`); if you change the sketch, keep that list or move finished
  folders, or bronze gets duplicates.
* The pipeline expectations show zero dropped rows on a known-good export.
* One gold number matches the same model exported with `sqlite-bim`.
* Grants: the job's run-as identity writes `bronze` and `silver`; readers get `gold` only.
