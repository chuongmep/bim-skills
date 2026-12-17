---
description: "Run a full BIM QA/QC check (health, IDS, naming, completeness) on an IFC model and produce a scored report"
argument-hint: "<path/to/model.ifc> [requirements.ids]"
---

Run the full QA/QC pipeline on: $ARGUMENTS

Use the `bim-auditor` agent if it is available; otherwise follow the pipeline in the
`qaqc-report` skill yourself:

1. Model health (`model-health-check`), table output first, then `--format issues`.
2. IDS validation (`ids-validation`) if an `.ids` file was given or exists next to the
   model.
3. Naming check (`naming-convention-check`) with the project rules file, or the
   template if there is none.
4. Completeness (`parameter-completeness`) with the project requirements, or the
   template if there is none.
5. Merge everything with `qaqc-report` into `qa-<model name>/qa-report.html` and `.md`.

Finish with the score, the blocking findings grouped by pattern, and the report paths.
Do not modify the model.
