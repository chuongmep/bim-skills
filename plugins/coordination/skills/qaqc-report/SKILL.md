---
name: qaqc-report
description: Merges BIM QA/QC results (bim-skills issues JSON from model health, IDS validation, naming, completeness and clash checks) into one scored report in Markdown and self-contained HTML, with a severity-by-category matrix, issue table and filter. Use when the user asks for a QA/QC report, model audit report, check summary, model quality score, or wants several check outputs combined for a submission review or client.
---

# QA/QC report

Combines the outputs of the other checks into one report people can act on.

## Run it

From this skill folder:

```bash
uv run scripts/build_report.py health.json ids.json naming.json completeness.json \
    --title "Tower A - Stage 4 model QA" --project PRJ01 \
    --md qa-report.md --html qa-report.html --merged qa-issues.json
```

| Option | Purpose |
|---|---|
| inputs | one or more `bim-skills/issues@1` files (any order) |
| `--md` | Markdown report, paste into a wiki, email or meeting minutes |
| `--html` | single-file HTML with inline CSS and a filter box, safe to email |
| `--merged` | all issues renumbered `QA-0001...` in one issues file, ready for BCF |
| `--weights` | change score weights, e.g. `critical=20,major=5,minor=1,info=0` |

## The full pipeline

Produce the inputs with the sibling skills, then merge:

```bash
uv run ../model-health-check/scripts/model_health.py model.ifc --format issues -o out/health.json
uv run ../ids-validation/scripts/ids_validate.py req.ids model.ifc --issues out/ids.json --html out/ids.html
uv run ../naming-convention-check/scripts/check_names.py model.ifc --rules rules.json --format issues -o out/naming.json
uv run ../parameter-completeness/scripts/check_completeness.py model.ifc --requirements req.json --format issues -o out/completeness.json
uv run scripts/build_report.py out/*.json --title "..." --md out/qa-report.md --html out/qa-report.html
```

The check scripts exit `1` when they find issues; that is expected, keep going.

## Score

`score = max(0, 100 - sum(weight[severity] for each open issue))`, default weights
critical 10, major 5, minor 2, info 0. Grades: A >= 90, B >= 75, C >= 60, D >= 40, F.

The score is deliberately simple: use it to show the *trend* between submissions of
the same model with the same checks, never to compare different projects.

## Writing the summary for people

After generating the files, write a short cover note (Markdown or email):

1. Score and grade, and the change since the last submission if known.
2. Blocking items: every critical issue and the major ones that stop the next step
   (federation, quantity take-off, handover).
3. Patterns, not lists: "18 walls on Level 03 have no FireRating" instead of 18 rows.
4. Who should act: map categories to disciplines/authors from the BEP responsibility
   matrix.
5. Next submission date and the acceptance threshold (for example: no critical, no
   major, score >= 90).

To send issues back into authoring tools, convert `--merged` output to BCF with the
`bcf-workflow` skill (`data` plugin).
