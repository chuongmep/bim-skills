---
name: energy-modeling
description: "Prepares and runs building energy models from BIM - what the analysis is for (early massing, code compliance, certification, HVAC options), exporting analytical geometry (gbXML, IFC spaces, Revit energy settings) and fixing it, inputs (weather files, constructions, internal loads, schedules, HVAC systems), tools (EnergyPlus and OpenStudio, IES VE, DesignBuilder, Forma, Ladybug and Honeybee), a gbXML checker (units, missing or dangling adjacencies, zero-area surfaces, window-to-wall ratio), baseline methods (ASHRAE 90.1 Appendix G, national energy codes), calibration criteria (ASHRAE Guideline 14) and result checks, and reporting. Use when the user sets up an energy simulation from a model, checks energy model inputs or results, or compares design options by energy use. Not for daylight (daylight-solar) or embodied carbon (embodied-carbon)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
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
2 April 2025, and access to them and their results ended on 1 July 2025 (results were not
migrated). The successor in Revit 2023.1 and later is Autodesk Insight Carbon Analysis,
also marketed as Forma Carbon Insights (operational and embodied carbon). Last verified:
2026-12 (Autodesk Revit help and GBS help page).

## 2. Geometry from BIM

* Export the **analytical model**, not the full model: gbXML from Revit (energy settings,
  room- or space-based), IFC with **2nd-level space boundaries**, or rebuild zones in the tool.
* IFC for simulation needs 2nd-level boundaries: each boundary is split where the space on
  the other side changes, so every face has one partner. Revit IFC export: *Modify setup >
  General > Space boundaries: 2nd Level*. Check the file: IFC4 has
  `IfcRelSpaceBoundary2ndLevel` instances (with `CorrespondingBoundary` set on internal
  faces); IFC2X3 has `IfcRelSpaceBoundary` with Name `2ndLevel`.
* Check a gbXML export before simulation:

  ```bash
  uv run scripts/gbxml_check.py model.xml          # units, adjacencies, zero areas, WWR per orientation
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
* National energy codes have their own methods (prescriptive envelope tables, a trade-off
  path such as OTTV, or a whole-building performance path), scope thresholds and
  transition dates. Use the edition in force for the project and cite its clauses.
* Certification rules (LEED, EDGE) set which method and tool versions are accepted; see
  `green-certification`.

## 5. Check the results

* Energy use intensity (kWh/m²·year) against benchmarks of the same type and climate.
* End-use breakdown (cooling, fans, lighting, equipment, pumps) looks plausible.
* Sensitivity: change one input (glazing, set point) and check the direction and size of
  the change.

| Check | Criterion (check the edition the project uses) |
|---|---|
| Unmet load hours, ASHRAE 90.1 Appendix G (2016 and later) | at most 300 h per year for baseline and proposed; proposed no more than 50 h above baseline |
| Calibration to monthly bills, ASHRAE Guideline 14 | CV(RMSE) at most 15 %, NMBE within ±5 % |
| Calibration to hourly data, ASHRAE Guideline 14 | CV(RMSE) at most 30 %, NMBE within ±10 % |

The thresholds are from Guideline 14-2014. Guideline 14-2023 is the current edition; that
it keeps the same thresholds is unverified, so check the 2023 text before citing it.

Calibrate existing buildings to these criteria before using the model to predict savings.

## 6. Report

Purpose, tool and version, weather file, zoning, inputs table with sources, results
(EUI, end uses, peak loads), comparison of options or with the baseline, and
limitations. Keep the model files with the report.

## Units

* gbXML declares units on the root (for example `lengthUnit`, `areaUnit`); check them, and
  keep SI vs IP consistent in inputs (W/m²K vs Btu/h·ft²·°F for U-values).
* General unit checks: `cad-interop`.

## Pitfalls

* An IFC with 1st-level space boundaries (one per wall and space) looks complete but has
  no partner faces, so heat transfer between zones is wrong: check for 2nd-level
  boundaries before simulating.
* Tool template defaults silently fill every input you did not set (constructions,
  infiltration, schedules, plant efficiencies): compare the model's inputs with the inputs
  table before the first run.
* Merging spaces of different orientation or use into one thermal zone averages away peak
  loads and unmet hours.
* Unmet load hours above the Appendix G limits make the baseline-proposed comparison
  invalid: fix sizing or zoning before reading savings.
* Orientation: a model exported in project north instead of true north shifts the solar
  gain of every facade; compare one facade's azimuth with the site plan.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
