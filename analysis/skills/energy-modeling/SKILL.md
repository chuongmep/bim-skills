---
name: energy-modeling
description: "Prepares, checks and reports building energy models from BIM - matching model detail to the purpose (massing, options, compliance, HVAC selection), gbXML and IFC space-boundary export, a gbXML checker (units, adjacencies, construction references, opening sizes, window-to-wall ratio by orientation, issues JSON), inputs and weather files, EnergyPlus, OpenStudio, IES VE, DesignBuilder and Honeybee, ASHRAE 90.1 Appendix G baselines, calibration statistics (CV(RMSE), NMBE) and the performance gap. Use when the user sets up an energy simulation from a model, checks gbXML or energy model inputs and results, calibrates a model to bills, or compares design options by energy use or EUI. Not for HVAC load sizing per space (mep-calculations), daylight (daylight-solar), embodied carbon (embodied-carbon) or credit rules (green-certification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Energy modelling

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Purpose decides the model

| Purpose | Level of detail | Typical tools |
|---|---|---|
| Early massing and orientation | Simple zones per orientation, default systems | Forma, Ladybug/Honeybee |
| Envelope and shading options | Real constructions and glazing, simple HVAC | DesignBuilder, IES VE, OpenStudio |
| Code compliance / certification | Rules of the method (baseline vs proposed) | Tools approved by the code or rating system |
| HVAC system selection | Detailed zones, schedules and plant | EnergyPlus/OpenStudio, IES VE, HAP, Trace |

State the purpose in the report; a massing model must not be used as compliance evidence.

**A design or compliance model is not a forecast of metered use.** It predicts energy
under standard assumptions (occupancy, plug loads, schedules, perfect controls); measured
use is often well above it (the performance gap: occupant behaviour, controls,
commissioning, plug loads). Say so in every report that quotes an EUI, and calibrate to
meters before predicting savings in an existing building (section 5).

## 2. Geometry from BIM

* Export the **analytical model**, not the full model: gbXML from Revit (energy settings,
  room- or space-based), IFC with **2nd-level space boundaries**, or rebuild zones in the tool.
* gbXML from Revit: export from Spaces (or Rooms) only when every space is bounded; the
  energy settings' analytical space and surface resolution decide whether small gaps
  close. Compare the space count in the gbXML with the space schedule.
* IFC for simulation needs 2nd-level boundaries: each boundary is split where the space
  on the other side changes, so every face has one partner. Revit IFC export: *Modify setup
  > General > Space boundaries: 2nd Level*. IFC4 has `IfcRelSpaceBoundary2ndLevel` (with
  `CorrespondingBoundary` on internal faces); IFC2X3 has `IfcRelSpaceBoundary` named `2ndLevel`.
* Check a gbXML export before simulation:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/energy-modeling/scripts/gbxml_check.py model.xml                    # findings and WWR per orientation
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/energy-modeling/scripts/gbxml_check.py model.xml --format issues    # issues JSON for bcf-workflow
  ```

  It reports missing units, spaces without surfaces, dangling space, construction and
  window-type references, interior surfaces with fewer than two spaces, zero areas,
  openings larger than their surface, duplicate ids, a file without spaces or surfaces, a missing site location, and the
  window-to-wall ratio per orientation (from the azimuth, else the polygon normal). Then
  check visually: closed spaces, no overlaps, shading surfaces, glazing on the right
  walls, and north (`shared-coordinates`).
* Merge spaces into **thermal zones** by use, orientation and system.

## 3. Inputs

| Input | Source |
|---|---|
| Weather file | TMYx or another recent-period typical year for the nearest representative station; state the file and period. For long-life HVAC or resilience decisions also run a future-climate file. Sizing design days come from the climatic design conditions, not from the typical year |
| Constructions | U-values, SHGC and VT from the specification, not tool defaults |
| Internal loads | People, lighting and equipment densities from the brief or the method |
| Schedules | Occupancy, lighting, equipment, HVAC by space type |
| HVAC | System type, efficiencies (COP/EER, fan power), set points, outdoor air |
| Infiltration | From the airtightness target or the method default |

Keep an inputs table with the source of each value; most energy model errors are input
errors, not software errors.

## 4. Baselines and codes

* **ASHRAE 90.1 Appendix G** (performance rating method) is used by LEED and many others:
  the proposed model is compared with a baseline generated by rule (building rotated
  through four orientations, baseline HVAC by building type and size). Hand-built
  baselines draw most reviewer comments: use the tool's automated baseline where the
  rating system accepts it.
* Editions matter: 90.1-2025 is published (Appendix G revised, new Appendix M for net-zero
  operational energy); rating systems and codes cite older ones. LEED v5 EAp2 accepts
  90.1-2019 with addendum cr or 90.1-2022 (editions by registration date:
  `green-certification`). Last verified: 2026-12-17 (ashrae.org, LEEDuser).
* National energy codes have their own methods (prescriptive tables, trade-off path,
  whole-building path), scope thresholds and transition dates: use the edition in force
  and cite its clauses.
* Tool versions: OpenStudio releases bundle a specific EnergyPlus version; check both
  against the rating system's accepted list.

## 5. Check the results

* Energy use intensity (kWh/m²·year) against benchmarks of the same type and climate.
* End-use breakdown (cooling, fans, lighting, equipment, pumps) looks plausible.
* Sensitivity: change one input (glazing, set point) and check the direction and size of
  the change.

| Check | Criterion (check the edition the project uses) |
|---|---|
| Unmet load hours, ASHRAE 90.1 Appendix G | at most 300 h per year for baseline and for proposed (more only with the rating authority's approval). The extra rule that the proposed design stays within 50 h of the baseline is in 90.1-2007; it is not in the 2016 and 2025 texts checked (editions between: check). Last verified: 2026-12-19 (PNNL-26917; a state's published 90.1-2025 Appendix G; ASHRAE interpretation IC 90.1-2007-03) |
| Calibration to monthly bills, ASHRAE Guideline 14 | CV(RMSE) at most 15 %, NMBE within ±5 % |
| Calibration to hourly data, ASHRAE Guideline 14 | CV(RMSE) at most 30 %, NMBE within ±10 % |

The calibration thresholds are from Guideline 14-2014; that the 2023 edition keeps them
is unverified, so check the 2023 text before citing it. Calibrate on at least 12
consecutive months; limits met on fewer periods are not evidence (the script warns). Compute them with:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/energy-modeling/scripts/calibration_stats.py bills.csv --interval monthly          # period,measured,simulated
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/energy-modeling/scripts/calibration_stats.py hourly.csv --interval hourly --cvrmse 30 --nmbe 10 --format json
```

## 6. Report

Purpose, tool and version (and bundled engine), weather file and period, zoning, inputs
table with sources, results (EUI, end uses, peak loads, unmet hours), comparison of
options or with the baseline, the performance-gap caveat, and limitations. Keep the model
files with the report.

## Limits

* `gbxml_check.py` checks structure, references, areas and WWR. It does not check closed
  volumes, overlapping or intersecting surfaces, whether an opening lies inside its host
  polygon, construction properties or schedules: open the file in a viewer or the tool.
* Orientation from a polygon takes +y of the gbXML coordinates as north, like the
  Azimuth element; a model exported in project north is wrong in both.
* Interzone heat transfer, thermal bridges, natural ventilation and airflow are
  simplified in most whole-building tools; questions about them need a detailed tool
  or a separate study.
* Results with unmet hours above the limit, or with default templates left in, are not
  usable for comparisons.
* `calibration_stats.py` uses the Guideline 14 form (n - p); other protocols use n or
  n - 1, which changes results with few periods.
* Units: gbXML declares `lengthUnit` and `areaUnit` on the root; keep SI and IP inputs
  apart (W/m²K vs Btu/h·ft²·°F). General unit rules: `ifc`.

## Pitfalls

* An IFC with 1st-level space boundaries looks complete but has no partner faces, so heat
  transfer between zones is wrong.
* Tool template defaults silently fill every input you did not set: compare the model's
  inputs with the inputs table before the first run.
* Merging spaces of different orientation or use into one zone averages away peak loads
  and unmet hours.
* Unmet hours above the Appendix G limits make the baseline-proposed comparison invalid.
* Autodesk Insight Energy Analysis and Green Building Studio closed on 1 July 2025
  (no new models after 2 April 2025, results not migrated); Revit's successor is Insight
  Carbon Analysis (Forma Carbon Insights). Use another engine for energy. Last verified:
  2026-12 (Autodesk Revit help and GBS help page).

## Resources and evals

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
Output-quality test cases: [evals/evals.json](evals/evals.json).
