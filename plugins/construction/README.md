# construction

Construction with BIM: quantity takeoff from IFC in SI units, 5D cost estimation with a pricing script, 4D scheduling with a task-link checker and IFC writer, site logistics with a crane load-chart check, field BIM with setting-out export, progress tracking and as-built verification.

| Skill | What it does | Script |
|---|---|---|
| [quantity-takeoff](skills/quantity-takeoff/SKILL.md) | Measurement rules, exporter deductions and joins, grouped takeoff in SI (aggregates counted once, missing quantities counted per group), revision comparison, reconciliation | `qto_from_ifc.py`, `qto_compare.py` |
| [cost-estimation](skills/cost-estimation/SKILL.md) | Estimate classes, cost breakdown, unit rates with currency and base date, escalation, risk-based contingency, 5D links, revision comparison | `cost_from_qto.py` |
| [4d-scheduling](skills/4d-scheduling/SKILL.md) | Schedule and model preparation, task links (summary and milestone rows, predecessors), IFC work schedule, TimeLiner data sources, Synchro, Bonsai, sequence review | `link_schedule.py` |
| [site-logistics](skills/site-logistics/SKILL.md) | Layout by phase, tower, luffing and mobile cranes, load chart check with minimum radius, hook height and critical lifts, wind limits | `crane_reach.py` |
| [field-bim](skills/field-bim/SKILL.md) | Field tools, light models, setting-out points from IFC with duplicate checks and controller column order, accuracy chain, site issues and inspections | `setting_out.py` |
| [progress-tracking](skills/progress-tracking/SKILL.md) | Status definitions, rules of credit, status write-back with date checks, weighted percent complete, earned value and earned schedule | `progress_to_ifc.py`, `progress_summary.py` |
| [as-built-verification](skills/as-built-verification/SKILL.md) | Tolerances, measurement uncertainty, CloudCompare deviation command and colour bands, deviation per element with coverage, as-built acceptance | `deviation_classes.py`, `deviation_by_element.py` |

Install: `/plugin install construction@bim-skills`.
