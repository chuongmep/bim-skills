---
name: energy-modeling
description: Prepares and runs building energy models from BIM - what the analysis is for (early massing, code compliance, certification, HVAC options), exporting analytical geometry (gbXML, IFC spaces, Revit energy settings) and fixing it, inputs (weather files, constructions, internal loads, schedules, HVAC systems), tools (EnergyPlus and OpenStudio, IES VE, DesignBuilder, Autodesk Insight, Ladybug and Honeybee), baseline methods (ASHRAE 90.1 Appendix G, national energy codes such as QCVN 09 in Vietnam), calibration and result checks, and reporting. Use when the user sets up an energy simulation from a model, checks energy model inputs or results, or compares design options by energy use. Not for daylight (daylight-solar) or embodied carbon (embodied-carbon).
---

# Energy modelling

## 1. Purpose decides the model

| Purpose | Level of detail | Typical tools |
|---|---|---|
| Early massing and orientation | Simple zones per orientation, default systems | Insight, Ladybug/Honeybee, Forma |
| Envelope and shading options | Real constructions and glazing, simple HVAC | DesignBuilder, IES VE, OpenStudio |
| Code compliance / certification | Rules of the method (baseline vs proposed) | Tools approved by the code or rating system |
| HVAC system selection | Detailed zones, schedules and plant | EnergyPlus/OpenStudio, IES VE, HAP, Trace |

State the purpose in the model report; a massing model must not be used as compliance
evidence.

## 2. Geometry from BIM

* Export the **analytical model**, not the full model: gbXML from Revit (energy settings,
  room- or space-based), IFC with IfcSpace boundaries, or rebuild zones in the tool.
* Check before simulation: closed spaces, no gaps or overlaps, correct adjacencies
  (interior vs exterior surfaces), shading surfaces, glazing on the right walls, and
  north orientation (`shared-coordinates`).
* Merge spaces into **thermal zones** by use, orientation and system; fewer zones run
  faster and are easier to check.

## 3. Inputs

| Input | Source |
|---|---|
| Weather file | EPW/TMY for the nearest station; state the file and period |
| Constructions | U-values, SHGC and VT from the specification, not tool defaults |
| Internal loads | People, lighting and equipment densities from the brief or the method |
| Schedules | Occupancy, lighting, equipment, HVAC by space type |
| HVAC | System type, efficiencies (COP/EER, fan power), set points, outdoor air |
| Infiltration | From airtightness target or method default |

Keep an inputs table with the source of each value; most energy model errors are input
errors, not software errors.

## 4. Baselines and codes

* **ASHRAE 90.1 Appendix G** (performance rating method) is used by LEED and many others:
  the proposed model is compared with a rule-defined baseline.
* National codes: in Vietnam, **QCVN 09** on energy-efficient buildings (check the current
  edition and its compliance paths); other countries have their own methods.
* Certification rules (LEED, EDGE, LOTUS) set which method and tool versions are
  accepted; see `green-certification`.

## 5. Check the results

* Energy use intensity (kWh/m²·year) against benchmarks of the same type and climate.
* End-use breakdown (cooling, fans, lighting, equipment, pumps) looks plausible; unmet
  load hours within the method's limit.
* Sensitivity: change one input (glazing, set point) and check the direction and size of
  the change.
* For existing buildings, calibrate against metered data (for example ASHRAE Guideline
  14 criteria) before using the model to predict savings.

## 6. Report

Purpose, tool and version, weather file, zoning, inputs table with sources, results
(EUI, end uses, peak loads), comparison of options or with the baseline, and
limitations. Keep the model files with the report.

## Units

* gbXML declares units on the root (for example `lengthUnit`, `areaUnit`); check them, and
  keep SI vs IP consistent in inputs (W/m²K vs Btu/h·ft²·°F for U-values).
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
