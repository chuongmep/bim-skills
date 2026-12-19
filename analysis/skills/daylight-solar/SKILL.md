---
name: daylight-solar
description: "Runs and checks daylight, glare, sun-hours and solar radiation studies from BIM and Rhino models - choosing metrics (daylight factor, sDA and ASE to IES LM-83, UDI, EN 17037, DGP glare), LEED v4.1 and v5 daylight scoring, model and material inputs (reflectance, glazing VT), sensor grids, tools (Radiance-based Ladybug Tools and Honeybee, ClimateStudio, Revit Lighting Analysis, IES VE), a script that turns grid results into area passing per space and an area-weighted total, shadow studies, and radiation maps for PV and shading. Use when the user analyses daylight or glare, checks a design against a daylight standard or LEED daylight credit, studies shadows on neighbours, or estimates PV potential from solar radiation. Not for energy simulation (energy-modeling), electric lighting design (DIALux and similar tools) or credit tracking (green-certification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Daylight and solar studies

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Pick the metric for the question

| Question | Metric | Notes |
|---|---|---|
| Is there enough daylight? (simple, overcast sky) | Daylight factor (DF) | Static; climate-independent |
| Enough daylight over the year? | sDA (spatial daylight autonomy, e.g. sDA300/50%) | Climate-based, uses the weather file |
| Too much direct sun? | ASE (annual sunlight exposure, e.g. ASE1000,250) | Pair it with sDA |
| Useful range of daylight | UDI (useful daylight illuminance) | Shows both too little and too much |
| European standard levels | EN 17037 (minimum, medium, high) | Four criteria: daylight provision, view out, sunlight exposure, glare |
| Will occupants be dazzled? | DGP (daylight glare probability) from a view | Per view point and time |

Certification credits define their own metric and thresholds (LEED, BREEAM, WELL); use
those exactly when the study is for a credit. Grid, height, sky and Radiance settings per
metric, and the LEED v4, v4.1 and v5 daylight rules:
[references/metric-settings.md](references/metric-settings.md). Read it before setting up
any study for a standard or a credit. Rating-system versions: `green-certification`.

## 2. Prepare the model

* Simplify: walls, floors, ceilings, glazing, frames, shading and nearby buildings;
  drop furniture and small details unless they block light.
* Assign **materials**: surface reflectance (for example ceiling ~0.8, walls ~0.5, floor
  ~0.2 if not specified) and the glazing **visible transmittance** from the product data.
  Model the frames, or derate VT for the frame fraction: VT of the glass alone overstates
  daylight. Include a maintenance (dirt) factor where the method asks for one. Record the
  values used.
* Sensor grids at the height, spacing and border the metric sets (in the reference file).
  Only regularly occupied floor area counts for LEED; mark it in the room data.
* Location, weather file and **true north** from the survey (`shared-coordinates`): a few
  degrees of north error changes facade sun-hours noticeably.

## 3. Tools

* **Ladybug Tools / Honeybee** (Grasshopper, free, Radiance and EnergyPlus engines):
  sun path, radiation, annual daylight, glare.
* **ClimateStudio** (Rhino), **IES VE**, **DIALux evo** (daylight and electric lighting).
* **Revit Lighting Analysis** (Analyze tab, runs on Autodesk cloud, quick illuminance and
  LEED-style checks; documented in the Revit 2026 help, unavailable for Revit 2019 and
  older; the Revit 2027 help was not checked (unverified)). The retirement of Insight
  *energy* analysis did not include Insight Lighting or Solar Analysis (Autodesk FAQ);
  see `energy-modeling`.

## 4. Sun and shadow

* Sun path diagrams and shadow studies for key dates (solstices, equinoxes) and hours,
  for planning and neighbour impact. Include the context model: the result is only as
  good as the surrounding buildings and trees modelled.
* Sun-hours on facades, open spaces and neighbours' windows where local rules ask for
  them; use the dates and hours those rules set.

## 5. Solar radiation and PV

* Annual radiation (kWh/m²) on roofs and facades from the weather file, with context
  shading.
* A radiation map gives the resource, not the yield: inverter, temperature, soiling,
  wiring and mismatch losses come on top. Use PVWatts, PVsyst or Honeybee-Energy with
  the module and system data for the yield figure.
* Use radiation maps to place shading where radiation is high and views matter less.

## 6. Report against targets

Metric and target, method edition (LM-83-12 or -23, EN 17037), sky and weather file,
simplifications, material values (reflectances, VT with or without frame), grid
settings, Radiance parameters, results as plans with the area passing, glare views if
needed, and the design changes tested. One row per space and metric (example table in
the reference file). Keep the inputs so the study can be rerun.

Turn the grid result (CSV `x,y,value` per sensor point from Honeybee, ClimateStudio or
another tool) and the space outlines (`space,x,y` per vertex, optional `part` for spaces
in several parts or with holes) into area passing per space and a total:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/daylight-solar/scripts/grid_passing.py sda.csv --spaces rooms.csv --threshold 50 --min-percent 55 --cell-area 0.36
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/daylight-solar/scripts/grid_passing.py sda.csv --spaces rooms.csv --threshold 50 --cell-area 0.36 --scale leed-v5
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/daylight-solar/scripts/grid_passing.py ase.csv --spaces rooms.csv --threshold 250 --compare gt --max-percent 20
```

The `TOTAL` line is area-weighted over all spaces, which is what LEED v4.1 and v5 score
(not the mean of the space percentages); `--scale leed-v4.1|leed-v5` turns it into
points, and is refused on an ASE run (`--compare gt` or `--max-percent`). It warns and exits 1 when points fall in no space (`--allow-outside` to report
only), a space fails, or a space in `--spaces` has no grid points. A zero-point space
cannot be assessed: it is listed in `empty_spaces`, counts as failing when a target is
given, and no LEED points are awarded from an incomplete grid.

## Limits

* `grid_passing.py` assumes a regular grid: with an irregular grid the share of points
  is not the share of area. It reads one metric per run; the LEED ASE condition is a
  second run. A space polygon with no grid point invalidates the LEED total: fix the
  grid or remove the space from the occupied list, do not score the partial grid.
* sDA moves several points with ceiling and wall reflectance, glazing VT and exterior
  obstructions. Before reporting a result near a threshold, run a sensitivity
  (reflectance ±0.1, VT with and without frame).
* Even good Radiance models differ from measurements by a noticeable margin; report
  whole percentages, not decimals.
* An EN 17037 daylight-provision pass alone is not EN 17037 compliance: view out,
  sunlight exposure and glare are separate criteria.
* Units: grid size and sensor height are in model units (check Rhino's unit); lux vs
  foot-candles. General unit rules: `ifc`.

## Pitfalls

* Preview-quality Radiance settings give plausible but wrong numbers: use the ambient
  bounces the method sets (reference file) and record the parameters.
* Blinds: ASE is computed with blinds open and sDA with blinds operated as LM-83 says; one
  blind state for both gives the wrong pair.
* Grid values are not lux: an sDA grid holds the % of occupied hours at or above 300 lx,
  an ASE grid the hours above 1000 lx of direct sun (`--compare gt`, 250).
* LEED versions score daylight differently (v4: area share with an ASE cap; v4.1 and v5:
  average sDA, ASE only triggers a glare explanation, at 10 % in v4.1 and 20 % ASEnet in
  v5): use the version the project registers under.

## Resources and evals

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
Output-quality test cases: [evals/evals.json](evals/evals.json).
