# analysis

Building performance and engineering analysis from BIM: embodied carbon from IFC, energy modelling, daylight and solar studies, green certification (LEED, EDGE and others), structural analysis exchange and MEP calculations with duct, pipe and voltage drop scripts.

| Skill | What it does | Script |
|---|---|---|
| [embodied-carbon](skills/embodied-carbon/SKILL.md) | Scope and modules, factors from EPDs and databases, kgCO2e from IFC materials (leaf elements, SI units), hotspots | `carbon_from_ifc.py` |
| [energy-modeling](skills/energy-modeling/SKILL.md) | Purpose, analytical geometry, gbXML checks and WWR, baselines (ASHRAE 90.1, national codes), calibration criteria | `gbxml_check.py` |
| [daylight-solar](skills/daylight-solar/SKILL.md) | Daylight and glare metrics with grid and Radiance settings, % area passing per space, sun and shadow, radiation and PV | `grid_passing.py` |
| [green-certification](skills/green-certification/SKILL.md) | LEED, EDGE and others: credit tracker template, BIM evidence, IDS for evidence properties | – |
| [structural-analysis-exchange](skills/structural-analysis-exchange/SKILL.md) | Analytical model, Robot/CSiXRevit/midas/RFEM/SAF/IFC routes, mapping, exchange checks | `structural_counts.py` |
| [mep-calculations](skills/mep-calculations/SKILL.md) | Design criteria, loads, duct and pipe sizing, critical path, cable sizing and voltage drop, fixture units | `mep_sizing.py`, `voltage_drop.py` |

Results from these skills support engineers and assessors; they do not replace
code-compliance sign-off.

Install: `/plugin install analysis@chuongmep-aec-skills`.
