# analysis

Building performance and engineering analysis from BIM: embodied carbon from IFC, energy modelling, daylight and solar studies, green certification (LEED, EDGE, LOTUS), structural analysis exchange and MEP calculations with a duct and pipe sizing script.

| Skill | What it does | Script |
|---|---|---|
| [embodied-carbon](skills/embodied-carbon/SKILL.md) | Scope and modules, factors from EPDs and databases, kgCO2e from IFC materials, hotspots | `carbon_from_ifc.py` |
| [energy-modeling](skills/energy-modeling/SKILL.md) | Purpose, analytical geometry, inputs, baselines (ASHRAE 90.1, QCVN 09), result checks | – |
| [daylight-solar](skills/daylight-solar/SKILL.md) | Daylight and glare metrics, model preparation, sun and shadow, radiation and PV | – |
| [green-certification](skills/green-certification/SKILL.md) | LEED, EDGE, LOTUS and others: credit tracker, BIM evidence, submission | – |
| [structural-analysis-exchange](skills/structural-analysis-exchange/SKILL.md) | Analytical model, Robot/ETABS/SAF/IFC routes, mapping, exchange checks | – |
| [mep-calculations](skills/mep-calculations/SKILL.md) | Design criteria, loads from spaces, duct and pipe sizing, electrical checks | `mep_sizing.py` |

Results from these skills support engineers and assessors; they do not replace
code-compliance sign-off.

Install: `/plugin install analysis@bim-skills`.
