# planning

Project planning and scheduling: CPM fundamentals, Primavera P6, Microsoft Project, other scheduling tools and exchange, schedule quality checks (DCMA), updating, schedule risk analysis and delay analysis.

| Skill | What it does | Script |
|---|---|---|
| [delay-analysis](skills/delay-analysis/SKILL.md) | Supports preparing time-related claims and extension of time submissions | `windows_analysis.py`; templates: delay event register, EOT outline |
| [ms-project](skills/ms-project/SKILL.md) | Builds and maintains construction schedules in Microsoft Project desktop | VBA constraint audit |
| [primavera-p6](skills/primavera-p6/SKILL.md) | Works in Oracle Primavera P6 (Professional and EPPM) for construction schedules | `xer_summary.py` |
| [schedule-quality-check](skills/schedule-quality-check/SKILL.md) | Checks the quality of a CPM schedule before submission or after each update, using DCMA 14-point style metrics | `schedule_check.py` |
| [schedule-risk-analysis](skills/schedule-risk-analysis/SKILL.md) | Monte Carlo schedule risk analysis: P50/P80 dates, chance of a target, criticality | `qsra.py` |
| [schedule-updating](skills/schedule-updating/SKILL.md) | Runs the schedule update cycle | `update_trend.py`; templates: S-curve, monthly narrative |
| [scheduling-fundamentals](skills/scheduling-fundamentals/SKILL.md) | Builds sound critical path method (CPM) schedules in any tool | `cpm_calc.py`; template: basis of schedule |
| [scheduling-tools](skills/scheduling-tools/SKILL.md) | Helps choose a scheduling tool, move schedules between tools and compare two schedules | `schedule_compare.py` |

Every script reads Primavera P6 XER and Microsoft Project MSPDI XML with the standard library only. They read stored dates; `cpm_calc.py` and `qsra.py` recalculate an approximate network (working days, no holidays, no constraints), so confirm results in the scheduling tool.

Install: `/plugin install planning@bim-skills`. Roadmap: [docs/catalog.md](../../docs/catalog.md).
