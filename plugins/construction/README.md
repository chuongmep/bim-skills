# construction

Construction with BIM: quantity takeoff from IFC in SI units, 5D cost estimation with a pricing script, 4D scheduling with a task-link checker and IFC writer, site logistics with a crane load-chart check, field BIM with setting-out export, progress tracking and as-built verification.

| Skill | What it does | Script |
|---|---|---|
| [quantity-takeoff](skills/quantity-takeoff/SKILL.md) | Measurement rules, base quantities, grouped takeoff in SI (aggregates counted once), reconciliation | `qto_from_ifc.py` |
| [cost-estimation](skills/cost-estimation/SKILL.md) | Estimate levels, cost breakdown, unit rates, 5D links, revision comparison, cost report | `cost_from_qto.py` |
| [4d-scheduling](skills/4d-scheduling/SKILL.md) | Schedule and model preparation, task links, IFC work schedule, TimeLiner/Synchro/Bonsai, sequence review | `link_schedule.py` |
| [site-logistics](skills/site-logistics/SKILL.md) | Layout by phase, cranes and hoists, lift radius and load chart check, 3D/4D checks | `crane_reach.py` |
| [field-bim](skills/field-bim/SKILL.md) | Field tools, light models, setting-out points from IFC, site issues and inspections | `setting_out.py` |
| [progress-tracking](skills/progress-tracking/SKILL.md) | Status definitions, capture methods, status write-back to IFC, planned vs actual, earned value | `progress_to_ifc.py` |
| [as-built-verification](skills/as-built-verification/SKILL.md) | Tolerances, scans, deviation analysis by tolerance class, as-built acceptance | `deviation_classes.py` |

Install: `/plugin install construction@chuongmep-aec-skills`.
