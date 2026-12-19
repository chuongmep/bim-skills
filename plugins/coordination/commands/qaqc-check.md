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
3. Naming check (`naming-convention-check`) only with a project rules file. Without one,
   skip it: the shipped template encodes sample names, so on a real model every element
   fails and the score means nothing.
4. Completeness (`parameter-completeness`) only with project requirements (or the IDS),
   for the same reason.
5. Merge everything with `qaqc-report` into `qa-<model name>/qa-report.html` and `.md`
   (default `pattern` score mode).

Finish with the score, the blocking findings grouped by pattern, which checks were skipped
for lack of project rules, the report's "Not checked" list, and the report paths.
Do not modify the model.
