---
name: midp-tidp
description: "Plans and checks ISO 19650 information delivery - task information delivery plans (TIDP) per task team and the master information delivery plan (MIDP) for the delivery team. Includes a CSV template and a script that merges TIDPs into an MIDP and flags invalid container names, missing fields, bad dates, duplicates, unknown, late or circular predecessors, production starts after delivery, unknown suitability codes, type codes that disagree with the name, missing milestones, forecast slips and late or overdue deliverables, with progress KPIs per task team. Use when the user asks for a MIDP, TIDP, information delivery plan, deliverables register, document register or drawing register, or wants to know which deliverables are late. Not for issuing or logging a transmittal (see transmittal) or validating container names in detail (see naming-convention)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# MIDP and TIDP

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

* **TIDP** (ISO 19650-2, 5.4.4): each task team's list of information containers, with
  responsible person, level of information need, production duration and planned
  delivery date.
* **MIDP** (5.4.5): the lead appointed party's collation of all TIDPs, aligned to the
  project's information delivery milestones and dependencies.

The MIDP is a living register: update actual dates as containers are shared and published.
It is not the construction programme: link its milestones to the programme, but do not
track construction activities in it.

## Template

Copy [assets/tidp-template.csv](assets/tidp-template.csv), one file per task team.

| Column | Required | Meaning |
|---|---|---|
| `container_name` | yes | Information container ID (see `naming-convention`) |
| `title` | yes | Human-readable title |
| `task_team` | yes | Producing task team |
| `planned_date` | yes | Planned delivery date, `YYYY-MM-DD` |
| `responsible` | | Person accountable for the container |
| `stage` | | Project stage / milestone |
| `information_type` | | Type code (DR, M3, SP ...) |
| `loin_ref` | | Reference to the level-of-information-need definition or IDS |
| `suitability` | | Target status code at delivery (S4 for stage approval, S6/S7 or A at formal exchanges; see below) |
| `production_start` | | Start of production, `YYYY-MM-DD` (the production duration runs to `planned_date`) |
| `forecast_date` | | Re-planned delivery date; `planned_date` stays the agreed baseline |
| `actual_date` | | Date actually delivered |
| `predecessor` | | Container(s) this one depends on, separated by `;` |
| `notes` | | Free text |

Extra columns are kept and passed through to the MIDP. TIDPs may be UTF-8, UTF-16 or
cp1252 and use `,`, `;` or tab as delimiter, so Excel's "CSV" works as saved.

**Baseline and forecast.** Never overwrite `planned_date` when a date moves: put the new
date in `forecast_date`, or lateness loses its reference. Re-baseline only through an
agreed MIDP revision.

**Target suitability.** Deliverables at the end of a stage normally go out as `S4`
(suitable for stage approval) and become `A<n>` once accepted; information for the
PIM/AIM at handover goes as `S6`/`S7`. `S2` (for information) suits background
information, not a stage deliverable. Codes are the UK National Annex ones; see
`iso-19650`.

## Build and check the MIDP

```bash
# merge every TIDP in a folder into one MIDP CSV
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --output midp.csv

# progress report as Markdown, judged at a given date
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --format md --as-of 2027-04-01 --output midp-report.md

# issues in the shared bim-skills issues JSON format
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --format json --output midp-issues.json

# a different naming convention, e.g. the 2021 UK National Annex (no fixed field lengths)
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --name-pattern "^[A-Z0-9]+(-[A-Z0-9]+){5}-[0-9]+$"

# project-specific suitability codes; type check against the 4th name field
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --status-codes "S1,S2,S3,S4,A1,A2" --type-field 4
```

Exit code 1 means issues were found (useful in CI or a scheduled check). The CSV output
adds `source_tidp` and an `issues` column per row.

Checks: required columns filled, container name pattern, ISO dates, duplicates across
TIDPs, `suitability` is a known code (UK NA by default, S5 rejected), `information_type`
equals the type/form field of the name (5th field; `--type-field 0` turns it off),
`production_start` not after `planned_date`, predecessors exist, are planned no later than
their successor and form no cycle, every row has a `stage` when the TIDPs use that column,
`actual_date` not in the future, **late** (planned date passed with no actual date:
`minor` up to 7 days, `major` beyond,
`critical` once the row's milestone has passed), **delivered late** (actual after planned)
and **forecast after plan**. The Markdown report starts with KPIs per task team: delivered,
on time, delivered late and overdue (not delivered). A CSV that already has a
`source_tidp` column (an MIDP written by the script) is skipped, so writing `--output`
into the TIDP folder is safe.

### Milestones

Give the agreed milestones as a CSV and the script checks the plan against them:

```csv
stage,date,information_types
3,2027-03-31,M3;DR
4,2027-09-30,M3;DR;SP
```

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/midp-tidp/scripts/build_midp.py tidps/ --milestones milestones.csv --format md
```

It reports milestones with no deliverables, deliverables planned after their milestone
date, required `information_type` codes with no deliverable at a milestone, and `stage`
values that are not in the file. Take the required types from the EIR delivery milestones.

## Workflow

1. Agree the milestones and the naming convention first (BEP section on delivery
   programme).
2. Each task team fills its TIDP from the responsibility matrix: one row per container.
3. Run the script, send the issue list back to task teams, repeat until clean.
4. Publish the MIDP; re-run weekly with `--as-of` to report progress and overdue items.

## Reviewing plans by hand

Also check what a script cannot: the deliverables at each milestone are the ones the EIR
asks for (the script checks only types and dates); durations are realistic; dependencies between teams (for example structure before MEP
coordination) appear as predecessors; every container has one accountable person.

## Limits

* No critical-path, float or resource calculation: predecessors are only checked for
  existence, order and cycles. Use the planning tool for the programme logic.
* A clean run proves dates, codes and structure, not content: it cannot tell whether a
  deliverable is the one the EIR asks for, or whether durations are realistic.
* The name check is a single regex; validate names against the project's code lists with
  `naming-convention`.
* Lateness is judged on dates in the TIDPs only; it does not read the CDE, so an
  unrecorded `actual_date` shows as late.

## Pitfalls

* TIDPs saved from Excel with locale dates (`01/04/2027`) fail the ISO date check; format
  the date columns as `YYYY-MM-DD` before saving the CSV.
* Without `--as-of` lateness is judged against today; give the reporting date for a
  period report so re-runs give the same answer. An `actual_date` after `--as-of` counts
  as not delivered yet.
* The default `--name-pattern` is the UK National Annex structure; for another
  convention pass its regex, or every row is flagged.
* `stage` values must match the milestones file exactly (`3`, not `Stage 3`), and
  several predecessors are separated by `;`, not `,`.

## Related skills

`naming-convention` (validate names with the full code lists), `bep-builder`,
`eir-air-oir`, `iso-19650`.
