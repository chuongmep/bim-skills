---
name: daylight-solar
description: "Runs daylight, glare, sun-hours and solar radiation studies from BIM and Rhino models - choosing metrics (daylight factor, sDA and ASE, UDI, EN 17037 levels, glare DGP), preparing geometry and materials (reflectance, glazing transmittance), sensor grids, tools (Radiance-based Ladybug Tools and Honeybee, ClimateStudio, Revit Lighting Analysis, IES VE), sun path and shadow studies, solar radiation on roofs and facades for PV and shading design, and reporting against targets. Use when the user analyses daylight or glare, checks a design against a daylight standard or certification credit, studies shadows on neighbours, or sizes PV from solar radiation. Not for energy simulation (energy-modeling)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Daylight and solar studies

## 1. Pick the metric for the question

| Question | Metric | Notes |
|---|---|---|
| Is there enough daylight? (simple, overcast sky) | Daylight factor (DF) | Static; climate-independent |
| Enough daylight over the year? | sDA (spatial daylight autonomy, e.g. sDA300/50%) | Climate-based, uses the weather file |
| Too much direct sun? | ASE (annual sunlight exposure, e.g. ASE1000,250) | Pair it with sDA |
| Useful range of daylight | UDI (useful daylight illuminance) | Shows both too little and too much |
| European standard levels | EN 17037 (minimum, medium, high) | Also covers view, sunlight exposure, glare |
| Will occupants be dazzled? | DGP (daylight glare probability) from a view | Per view point and time |

Certification credits define their own metric and thresholds (LEED, EDGE, WELL); use
those exactly when the study is for a credit. LEED v4 and v4.1 daylight thresholds:
[references/metric-settings.md](references/metric-settings.md); rating-system versions:
`green-certification`.

## 2. Prepare the model

* Simplify: walls, floors, ceilings, glazing, frames, shading and nearby buildings;
  drop furniture and small details unless they block light.
* Assign **materials**: reflectance of surfaces (for example ceiling ~0.8, walls ~0.5,
  floor ~0.2 if not specified) and **visible transmittance** of glazing from the product
  data. Record the values used.
* Sensor grids at the height, spacing and edge offset the metric sets (IES LM-83: 0.76 m,
  at most 0.6 m spacing; EN 17037: 0.85 m, EN 12464-1 grid, 0.5 m border). Full table
  per metric, with sky and Radiance settings: [references/metric-settings.md](references/metric-settings.md).
* Orientation and location from the project coordinates; weather file for the site.

## 3. Tools

* **Ladybug Tools / Honeybee** (Grasshopper, free, Radiance and EnergyPlus engines):
  sun path, radiation, annual daylight, glare.
* **ClimateStudio** (Rhino), **IES VE**, **DIALux evo** (also electric lighting).
* **Revit Lighting Analysis** (Analyze tab, runs on Autodesk cloud, quick illuminance
  and LEED-style checks; documented in the Revit 2026 help, unavailable for Revit 2019
  and older; the Revit 2027 help was not checked (unverified)).
  Autodesk's Insight *energy* analysis is retired; see `energy-modeling`.

## 4. Sun and shadow

* Sun path diagrams and shadow studies for key dates (solstices, equinoxes) and hours,
  for planning and neighbour impact.
* Sun-hours on facades, open spaces and windows of neighbours where regulations ask for
  them.

## 5. Solar radiation and PV

* Annual radiation (kWh/m²) on roofs and facades from the weather file, including
  shading from context.
* PV sizing: usable area above a radiation threshold, module efficiency and system
  losses from the product and design data; production estimates with PVWatts, PVsyst or
  Honeybee-Energy.
* Use radiation maps to design shading: devices where radiation is high and views
  less important.

## 6. Report

Metric and target, sky and weather data, model simplifications, material values, grid
settings, results as plans with the percentage of area passing, glare views if needed,
and the design changes tested. Use one row per space and metric with target, result,
area passing and pass/fail (example table in
[references/metric-settings.md](references/metric-settings.md)). Keep the inputs so the
study can be rerun after design changes.

Fill the table from the grid result (CSV of `x,y,value` per sensor point, exported from
Honeybee, ClimateStudio or another tool) and the space outlines (`space,x,y` per vertex):

```bash
uv run scripts/grid_passing.py sda.csv --spaces rooms.csv --threshold 50 --min-percent 55 --cell-area 0.36
uv run scripts/grid_passing.py ase.csv --spaces rooms.csv --threshold 250 --compare gt --max-percent 10
```

The script warns about points that fall in no space and exits 1 when a space fails.

## Units

* Illuminance in lux vs foot-candles; check the Rhino/model unit before analysis, as grid
  size and sensor height are in model units.
* General unit checks: `cad-interop`.

## Pitfalls

* Preview-quality Radiance settings give plausible but wrong numbers: use at least 6
  ambient bounces (`-ab 6`) for LM-83 sDA and direct sun only (`-ab 0`) for ASE, and record
  the parameters in the report.
* Blinds: ASE is computed with blinds open, sDA with blinds operated as LM-83 describes;
  one blind state for both gives the wrong pair.
* Grid values are not lux: an sDA grid holds the % of occupied hours at or above 300 lx
  (threshold 50), an ASE grid the hours above 1000 lx of direct sun (`--compare gt`, 250).
* LEED v4 and v4.1 score daylight differently (area share with an ASE cap vs the average
  sDA of the spaces, where ASE above 10 % needs a glare explanation, not a fail); use the
  version the project registers under ([references/metric-settings.md](references/metric-settings.md)).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
