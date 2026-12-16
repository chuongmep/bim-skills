---
name: energy-modeling
description: Prepares and runs building energy models from BIM - what the analysis is for (early massing, code compliance, certification, HVAC options), exporting analytical geometry (gbXML, IFC spaces, Revit energy settings) and fixing it, inputs (weather files, constructions, internal loads, schedules, HVAC systems), tools (EnergyPlus and OpenStudio, IES VE, DesignBuilder, Forma, Ladybug and Honeybee), a gbXML checker (units, missing adjacencies, window-to-wall ratio), baseline methods (ASHRAE 90.1 Appendix G, national energy codes such as QCVN 09:2017/BXD and QCVN 04-3:2026/BXD in Vietnam), calibration criteria (ASHRAE Guideline 14) and result checks, and reporting. Use when the user sets up an energy simulation from a model, checks energy model inputs or results, or compares design options by energy use. Not for daylight (daylight-solar) or embodied carbon (embodied-carbon).
---

# Energy modelling

## 1. Purpose decides the model

| Purpose | Level of detail | Typical tools |
|---|---|---|
| Early massing and orientation | Simple zones per orientation, default systems | Forma, Ladybug/Honeybee |
| Envelope and shading options | Real constructions and glazing, simple HVAC | DesignBuilder, IES VE, OpenStudio |
| Code compliance / certification | Rules of the method (baseline vs proposed) | Tools approved by the code or rating system |
| HVAC system selection | Detailed zones, schedules and plant | EnergyPlus/OpenStudio, IES VE, HAP, Trace |

State the purpose in the model report; a massing model must not be used as compliance
evidence.

Autodesk Insight Energy Analysis and Green Building Studio stopped taking models on
2 April 2025 and are retired; Autodesk now offers Forma Carbon Insights (operational and
embodied carbon) from Revit and Forma. Old Insight results are not migrated.

## 2. Geometry from BIM

* Export the **analytical model**, not the full model: gbXML from Revit (energy settings,
  room- or space-based), IFC with **2nd-level space boundaries**, or rebuild zones in the tool.
* IFC for simulation needs 2nd-level boundaries: each boundary is split where the space on
  the other side changes, so every face has one partner. Revit IFC export: *Modify setup >
  General > Space boundaries: 2nd Level*. Check the file: IFC4 has
  `IfcRelSpaceBoundary2ndLevel` instances (with `CorrespondingBoundary` set on internal
  faces); IFC2X3 has `IfcRelSpaceBoundary` with Name `2ndLevel`. 1st-level boundaries
  (one per wall and space) are not enough for heat transfer between zones.
* Check a gbXML export before simulation:

  ```bash
  uv run scripts/gbxml_check.py model.xml          # units, missing adjacencies, WWR per orientation
  ```

  Then check visually: closed spaces, no gaps or overlaps, shading surfaces, glazing on
  the right walls, and north orientation (`shared-coordinates`).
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
* Vietnam: **QCVN 09:2017/BXD** applies until **QCVN 04-3:2026/BXD** (Circular
  61/2026/TT-BXD) takes effect on 1 Feb 2027; projects whose feasibility study was submitted
  for appraisal before then may stay on QCVN 09:2017. QCVN 04-3 covers offices, hotels,
  hospitals, schools, shopping centres and apartment buildings of 2,500 m² floor area or
  more. Envelope compliance is either the prescriptive R-value and SHGC tables or the OTTV
  path (wall and roof OTTV limits); HVAC, lighting (LPD) and other equipment have their own
  requirements, and the measured energy performance indicator is reported after 12 months
  of operation (TCVN 13472:2022). Cite the clause from the text in force.
* Other countries have their own methods.
* Certification rules (LEED, EDGE, LOTUS) set which method and tool versions are
  accepted; see `green-certification`.

## 5. Check the results

* Energy use intensity (kWh/m²·year) against benchmarks of the same type and climate.
* End-use breakdown (cooling, fans, lighting, equipment, pumps) looks plausible.
* Sensitivity: change one input (glazing, set point) and check the direction and size of
  the change.

| Check | Criterion (check the edition the project uses) |
|---|---|
| Unmet load hours, ASHRAE 90.1 Appendix G (2016 and later) | at most 300 h per year for baseline and proposed; proposed no more than 50 h above baseline |
| Calibration to monthly bills, ASHRAE Guideline 14-2014 | CV(RMSE) at most 15 %, NMBE within ±5 % |
| Calibration to hourly data, ASHRAE Guideline 14-2014 | CV(RMSE) at most 30 %, NMBE within ±10 % |

Calibrate existing buildings to these criteria before using the model to predict savings.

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
