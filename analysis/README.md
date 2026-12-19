# analysis

Building performance and engineering analysis from BIM: embodied carbon from IFC, energy modelling, daylight and solar studies, green certification (LEED, BREEAM, EDGE and others), structural analysis exchange and MEP calculations. Every skill states its limits; scripts check inputs and report findings with exit codes.

| Skill | What it does | Scripts |
|---|---|---|
| [embodied-carbon](skills/embodied-carbon/SKILL.md) | Scope and modules (EN 15978), GWP indicator rules, factors from EPDs and databases, kgCO2e from IFC materials (leaf elements, SI units, modules D, D1 and D2 apart), factor-table checks, uncertainty | `carbon_from_ifc.py`, `factors_check.py` |
| [energy-modeling](skills/energy-modeling/SKILL.md) | Purpose, analytical geometry, gbXML checks (references, openings, WWR, issues JSON), weather, Appendix G baselines, calibration statistics, performance gap | `gbxml_check.py`, `calibration_stats.py` |
| [daylight-solar](skills/daylight-solar/SKILL.md) | Daylight and glare metrics with grid and Radiance settings, LEED v4.1/v5 scoring, area passing per space and area-weighted total, sun and shadow, radiation and PV | `grid_passing.py` |
| [green-certification](skills/green-certification/SKILL.md) | LEED v5 and v4.1, BREEAM V7.1, EDGE: credit tracker template and checker, BIM evidence, IDS for evidence properties | `credit_tracker_check.py` |
| [structural-analysis-exchange](skills/structural-analysis-exchange/SKILL.md) | Analytical model, Robot/CSiXRevit/midas/RFEM/SAF/IFC/Speckle routes, what each loses, mapping, exchange checks with section, node and load comparison | `structural_counts.py` |
| [mep-calculations](skills/mep-calculations/SKILL.md) | Design criteria, loads, duct and pipe sizing, critical path and balancing, voltage drop and short-circuit withstand, EN 12056-2 drainage flow | `mep_sizing.py`, `critical_path.py`, `voltage_drop.py`, `adiabatic_check.py`, `fixture_flow.py` |

Results from these skills support engineers and assessors; they do not replace
code-compliance sign-off.

Install: `/plugin install analysis@bim-skills`.
