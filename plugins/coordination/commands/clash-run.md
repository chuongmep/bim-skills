---
description: "Run a clash matrix on IFC models, triage the results and summarise them by discipline"
argument-hint: "<model.ifc> [more models...] [--config clash-matrix.json]"
---

Run a clash detection pass on these models: $ARGUMENTS

Follow the `clash-detection` and `clash-triage` skills. The scripts live in this plugin's
`skills/` folder. Below, `<plugin>` is that plugin folder: use `$CLAUDE_PLUGIN_ROOT` if it is
set in the shell, otherwise locate it from the path of the loaded `clash-detection` skill.

Steps:

1. Check that every model path exists. If no `--config` was given, use the starter matrix
   `<plugin>/skills/clash-matrix/assets/clash-matrix.json`. It has no `models` globs, so
   every test runs on every file: when the models are split by discipline, copy it next
   to the models, add globs such as `"models": ["*STR*"]` to each set, and say which file
   names you assume belong to which discipline.
2. With two or more models, check that they line up; stop and report if they do not (exit 1):

   ```bash
   uv run "<plugin>/skills/clash-detection/scripts/federation_check.py" <models>
   ```

3. Run duplicates on each model on its own (`ifc_clash.py <model> --mode duplicates`), then
   the clash detection script, writing issues JSON next to the first model, for example:

   ```bash
   uv run "<plugin>/skills/clash-detection/scripts/ifc_clash.py" <models> \
     --config <matrix.json> --format issues --output <dir>/clashes.json
   ```

   Exit code 1 means clashes were found; that is not an error.
4. Triage the result:

   ```bash
   uv run "<plugin>/skills/clash-triage/scripts/triage_clashes.py" <dir>/clashes.json \
     --locate <models> --output <dir>/clashes-triaged.json
   ```

5. Report back in a short summary:
   * clashes per test, and groups per responsible discipline and severity,
   * elements that were selected but not tested (the `tested M of N` lines),
   * the five most severe groups with location and a suggested fix,
   * likely false positives (structural connections, insulation, duplicates of linked
     models) and how to exclude them in the matrix,
   * the paths of the JSON files written.

Do not modify the models.
