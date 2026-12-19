---
name: qaqc-report
description: "Merges BIM QA/QC results (bim-skills issues JSON from model health, IDS validation, naming, completeness and clash checks) into one scored report in Markdown and self-contained HTML, with a severity-by-category matrix, issue table and filter. Use when the user asks for a QA/QC report, model audit report, check summary, model quality score, or wants several check outputs combined for a submission review or client. Not for running the checks themselves (model-health-check, ids-validation, naming-convention-check, parameter-completeness) or clash triage (clash-triage)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# QA/QC report

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Combines the outputs of the other checks into one report people can act on.

## Run it

From this skill folder:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/qaqc-report/scripts/build_report.py health.json ids.json naming.json completeness.json \
    --title "Tower A - Stage 4 model QA" --project PRJ01 \
    --md qa-report.md --html qa-report.html --merged qa-issues.json
```

| Option | Purpose |
|---|---|
| inputs | one or more `bim-skills/issues@1` files (any order) |
| `--md` | Markdown report, paste into a wiki, email or meeting minutes |
| `--html` | single-file HTML with inline CSS and a filter box, safe to email |
| `--merged` | all issues renumbered `QA-0001...` in one issues file, each with a stable `data.key` (the check's own key, or a hash of source, category, title and element GUIDs) so BCF topic GUIDs survive renumbering |
| `--weights` | change score weights, e.g. `critical=20,major=5,minor=1,info=0` |
| `--score-mode` | `pattern` (default), `density` (with `--elements N`) or `issue`; see Score |
| `--fail-on` | `critical`, `major` or `minor`: exit 1 when an open issue that bad exists (submission gate) |

Exit codes: 0 report written, 1 `--fail-on` gate failed, 2 bad input (also an unknown
severity, or no check results at all).

The report lists under **Not checked** what its inputs say they skipped: the
`skipped_checks` of the issues files (H05, H11-H13 with `--no-geometry --no-validate`, classes
with no elements) and clash tests with untested elements. The score does not cover them.

## The full pipeline

Produce the inputs with the sibling skills, then merge. The four producer scripts live
in their own skills in the same `coordination` plugin: `<plugin>` below is that plugin
folder (`$CLAUDE_PLUGIN_ROOT` when set, otherwise locate it from the loaded skill path).
If you installed only `qaqc-report`, install those skills too; it merges their output but
cannot run the checks itself.

```bash
uv run "https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/model-health-check/scripts/model_health.py" model.ifc --format issues -o out/health.json
uv run "https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/ids-validation/scripts/ids_validate.py" req.ids model.ifc --issues out/ids.json --html out/ids.html
uv run "https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/naming-convention-check/scripts/check_names.py" model.ifc --rules rules.json --format issues -o out/naming.json
uv run "https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/parameter-completeness/scripts/check_completeness.py" model.ifc --requirements req.json --format issues -o out/completeness.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/qaqc-report/scripts/build_report.py out/*.json --title "..." --md report/qa-report.md --html report/qa-report.html \
    --merged report/qa-issues.json
```

## Score

Default weights critical 10, major 5, minor 2, info 0; grades A >= 90, B >= 75, C >= 60,
D >= 40, F. The score is floored at 0.

| `--score-mode` | Penalty | Use when |
|---|---|---|
| `pattern` (default) | one weight per pattern: same check, category, severity and IFC class | a submission review: 300 untyped walls are one export fix, scored once |
| `density` | sum of per-issue weights per 100 elements (`--elements` = elements checked, e.g. `physical_elements` from `model_health.py --format json`) | comparing models or submissions of different size |
| `issue` | every open issue (the score up to bim-skills 0.9.1) | small models, or to compare with old reports |

Why: the per-issue score reaches 0/F on any real model (a few hundred elements without a
type already cost more than 100 points), so it stops telling a good model from a bad one.

Issues with the same category on the same elements from different checks are scored
once (by the heaviest), and the report says how many. The Markdown report lists the
patterns (count, check, class) before the issue table: write the cover note from that
table.

## Writing the summary for people

After generating the files, write a short cover note (Markdown or email):

1. Score and grade, and the change since the last submission if known.
2. What was not checked: the report's list, plus the checks you did not run at all (no IDS,
   no naming rules).
3. Blocking items: every critical issue and the major ones that stop the next step
   (federation, quantity take-off, handover).
4. Patterns, not lists: "18 walls on Level 03 have no FireRating" instead of 18 rows.
5. Who should act: map categories to disciplines/authors from the BEP responsibility
   matrix.
6. Next submission date and the acceptance threshold (for example: no critical, no
   major, score >= 90).

To send issues back into authoring tools, convert `--merged` output to BCF with the
`bcf-workflow` skill (`data` plugin).

## Limits

* The score is a project-internal trend indicator, not a standard quality measure: no
  standard defines it, and its value depends on which checks ran and how they report.
* It reads only `bim-skills/issues@1` files; it does not re-run or verify the checks. It
  cannot list a check whose file was not given, or skips an input does not record.
* De-duplication works only between findings with the same category and the same
  element GUIDs. The same problem reported under two categories (a duplicate also
  flagged as a naming clash) is counted twice.
* A "pattern" is a heuristic (check + category + severity + class): two different causes
  in one class merge, and one cause across several classes counts several times.
* `density` needs the element count from outside; a wrong count gives a wrong score.

## Pitfalls

* The check scripts exit `1` when they find issues. Do not chain them with `&&` or
  `set -e`, or the report is never built.
* Write `--merged` outside the input folder. An `out/*.json` glob would read it back on
  the next run (it is then skipped with a warning, by its source `coordination/qaqc-report`).
* IDS (`ids-validation`) and `parameter-completeness` often flag the same missing
  property, and H05 and `clash-detection --mode duplicates` the same copy. Pass only one
  of each pair; a duplicate can still appear again as a naming issue (another category).
* The score only shows a trend for the same model with the same checks, weights and
  score mode. Never compare scores across projects or after adding a check.
* Rules templates used as project rules (the sample naming or completeness files) produce
  100 % noise on a real model. Leave those checks out when the project has no rules.
