---
name: daylight-solar
description: Runs daylight, glare, sun-hours and solar radiation studies from BIM and Rhino models - choosing metrics (daylight factor, sDA and ASE, UDI, EN 17037 levels, glare DGP), preparing geometry and materials (reflectance, glazing transmittance), sensor grids, tools (Radiance-based Ladybug Tools and Honeybee, ClimateStudio, Revit Insight lighting, IES VE), sun path and shadow studies, solar radiation on roofs and facades for PV and shading design, and reporting against targets. Use when the user analyses daylight or glare, checks a design against a daylight standard or certification credit, studies shadows on neighbours, or sizes PV from solar radiation. Not for energy simulation (energy-modeling).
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

Certification credits define their own metric and thresholds (LEED, EDGE, LOTUS, WELL);
use those exactly when the study is for a credit.

## 2. Prepare the model

* Simplify: walls, floors, ceilings, glazing, frames, shading and nearby buildings;
  drop furniture and small details unless they block light.
* Assign **materials**: reflectance of surfaces (for example ceiling ~0.8, walls ~0.5,
  floor ~0.2 if not specified) and **visible transmittance** of glazing from the product
  data. Record the values used.
* Sensor grids at work-plane height (0.75–0.85 m, as the metric requires), with spacing
  and edge offset as the standard sets.
* Orientation and location from the project coordinates; weather file for the site.

## 3. Tools

* **Ladybug Tools / Honeybee** (Grasshopper, free, Radiance and EnergyPlus engines):
  sun path, radiation, annual daylight, glare.
* **ClimateStudio** (Rhino), **IES VE**, **DIALux evo** (also electric lighting),
  **Revit Insight lighting** (cloud, quick checks).
* Use the Radiance parameters the method requires (ambient bounces at least as the method
  states); low-quality settings give wrong numbers fast.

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
and the design changes tested. Keep the inputs so the study can be rerun after design
changes.

## Units

* Illuminance in lux vs foot-candles; check the Rhino/model unit before analysis, as grid
  size and sensor height are in model units.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
