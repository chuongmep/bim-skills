---
name: computational-design
description: "Plans computational design studies for AEC - framing the design problem as parameters, rules and metrics, parametric massing and facade panelisation, design-space exploration and optimisation (Galapagos and multi-objective solvers), rationalisation for fabrication (panel types, planarity, curvature) with panel_types.py, Pareto fronts from a run log with pareto.py, run budgets, sampling and sensitivity, and recording options so the chosen design can be traced and handed to BIM. Use when the user wants to explore design options, optimise a massing or facade, rationalise a free-form surface, or set up a parametric study. Not for Grasshopper wiring and data trees (grasshopper), RhinoCommon code (rhino-api) or pushing results into Revit (rhino-inside-revit)."
license: MIT
compatibility: "Studies run in Rhino 8 or 9 with Grasshopper; scripts need uv and Python 3.10+."
---

# Computational design

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Frame the problem before modelling

Write the study down on one page and confirm it with the user:

| Item | Example |
|---|---|
| Question | Which massing gives the most daylit floor area within the height limit? |
| Parameters (with ranges) | Storeys 8-14, footprint rotation 0-45°, courtyard width 12-24 m |
| Constraints (hard) | Height ≤ 45 m, site setbacks, gross floor area ≥ 18 000 m² |
| Metrics (objectives) | Daylit area (maximise), facade area (minimise), cost proxy |
| Fixed inputs | Site boundary, context buildings, climate file, code rules |
| Output | 3-5 ranked options with images, metrics table and the parameter values |

A metric must be computable from the model, have units, and match what the client
values. Agree the weighting with the user. Do not invent it.

## 2. Build the model

* Use one Grasshopper definition laid out as inputs → geometry → analysis → metrics →
  output, following the `grasshopper` skill (which also covers Rhino 9 / Grasshopper 2).
  Whether a given GH1 solver plug-in (Galapagos, Wallacei, Octopus, Opossum, Tunny) runs
  inside Grasshopper 2 is **not verified** (McNeel only says GH1 components run in GH2):
  run optimisation studies in GH1 until the plug-in's page confirms GH2.
* Keep the analysis simple enough for hundreds of runs: a coarse mesh and grid for
  daylight, area takeoffs instead of full detail.
* Daylight and energy: Ladybug Tools in Grasshopper (Honeybee-Radiance for daylight,
  Honeybee-Energy with EnergyPlus/OpenStudio for energy). Run the sweep at low fidelity
  (coarse grid, few ambient bounces, simplified zoning), then re-run the top 3 options at
  full fidelity and report the difference; if the ranking changes, the coarse metric is
  not good enough.

## 3. Explore and optimise

**Budget the runs before you start:** evaluations = population × generations (or the
sample count), and wall time = evaluations × seconds per run. At 30 s per run, 50 × 40
evaluations take about 17 hours. When one run takes more than about 30 s, use a
surrogate-based solver (Opossum, Tunny with TPE), coarsen the analysis, or cut
parameters.

**Sample, then screen:** with 4 or more parameters use a Latin hypercube or quasi-random
(Sobol, Halton: Optuna's QMC sampler in Tunny) sample from a pre-generated table instead
of a grid, which grows as levels^parameters. Run a
sensitivity check (one-at-a-time, or Sobol indices from the sample table) and freeze
parameters that barely move any metric before optimising.

**Normalise objectives** to 0-1 (by the range found in the sample) before a weighted
sum or penalty: otherwise a metric in m² swamps one in ratios.

| Approach | Use when |
|---|---|
| Manual sweep (sliders, a few options) | Few parameters, and the team wants to see each option |
| Full factorial or random sampling of the design space, recorded to a table | You need to understand trade-offs and sensitivities |
| Galapagos (built-in, single objective) | One metric, plus constraints written as penalties |
| Multi-objective solvers (Grasshopper plug-ins) | Two or more competing metrics. They return a Pareto front, not one answer |

| Solver | Method | Pick it for |
|---|---|---|
| Wallacei | Evolutionary, NSGA-II | Multi-objective runs with built-in analytics and clustering of the results |
| Octopus | Evolutionary, SPEA-2 / HypE | Multi-objective, with a live Pareto view |
| Opossum | Model-based (RBFOpt surrogate) | Slow analyses (daylight, CFD): fewer evaluations to a good result |
| Tunny | Optuna (TPE, NSGA-II, CMA-ES and more) | Choice of samplers, studies saved to a database and resumable |

Check each plug-in's Rhino version and licence on its download page before a project.

* Record **every** run with the columns of
  [assets/run_log_template.csv](assets/run_log_template.csv): `run_id, seed, timestamp,
  p_<parameter>..., m_<metric with unit>..., feasible, violations, geometry_ref` (a Speckle
  version, a `.3dm` path or an image). Keep infeasible runs with `feasible=false`.
* Find the front from the log (copy the template, fill it from the solver output):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/computational-design/scripts/pareto.py runs.csv --max m_daylit_area_m2 --min m_facade_area_m2 --plot front.png
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/computational-design/scripts/pareto.py runs.csv --max m_daylit_area_m2 --min m_facade_area_m2 --format csv > ranked.csv
  ```

  It adds a `front` layer to every feasible row (1 = Pareto front), lists infeasible
  and unusable rows (empty, `nan` or infinite objective, as failed solver runs write)
  instead of dropping them, and draws the first two objectives.
* Present the trade-offs with a scatter or parallel-coordinates plot. The "best" option
  is the user's decision.

## 4. Rationalise for delivery

For facades and free-form surfaces:

* **Panelisation:** count the unique panel types. Two panels are the same type when
  their sorted edge lengths and both diagonals match within the fabrication tolerance
  (for example ±2 mm). Sorted lengths merge a panel and its mirror image into one type;
  keep handed (mirrored) panels as separate types only if the fabricator counts them
  separately. Report the count with a histogram of the deviations.
* **Planarity:** for a quad, measure the distance between the two diagonals (shortest
  line between them), or the distance of the fourth corner from the plane through the
  other three; report both the value and the panel size. In Grasshopper: *Plane Fit* of
  the corners, then *Plane Closest Point* for each corner's distance; *Is Planar* only
  gives yes/no. Take the limit from the fabricator (for example glass cold-bending), not
  from a rule of thumb. Planarise, or split into triangles.
* **Curvature:** check the minimum radius against what the material can bend to.
* **Repetition:** report the share of the area covered by the 10 most common types.

Export the panel corners from Grasshopper (one row per panel: `id,x1,y1,z1,...,x4,y4,z4`,
corners in order around the panel) and run:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/computational-design/scripts/panel_types.py panels.csv --units m --tolerance 2 --max-warp 5
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/design/skills/computational-design/scripts/panel_types.py panels.csv --units m --tolerance 2 --handed --format json
```

It reports the type count, the top-10 area share, warp (diagonal distance) per panel and
a deviation histogram, and exits 1 when a panel exceeds `--max-warp`. A panel with an
unreadable coordinate is named and stops the run (exit 2). Grouping is
greedy, so near the tolerance edge the count can change by a few types with input order:
report the tolerance with the count.

## 5. Hand over

* Store the chosen option's parameter set with a name and a date, beside the definition.
* Bake it and hand it over with the checklist in `rhino-api` (Handover to BIM). Send it
  to Revit (`rhino-inside-revit`), IFC or Speckle.
* Write a short study report with the `document-writer` skill, or a deck with
  `presentation-deck`. Include the question, the method, the options and metrics, and
  the recommendation.

## Limits

* Evolutionary solvers do not guarantee the global optimum and do not repeat a result
  without a fixed seed (and the same plug-in version).
* A Pareto front is only as good as the chosen metrics and their fidelity: a coarse
  metric can reorder options (§2), and options outside the sampled ranges do not exist
  for the study.
* Sensitivity from a small sample is indicative, not proof; interactions between
  parameters can hide in one-at-a-time checks.
* `panel_types.py` handles quads only (split triangles and n-gons out first) and does not
  check curvature or bending radius.

## Pitfalls

* Options that fail a hard constraint, dropped in silence, hide where the feasible region
  ends: check the constraints first and mark failing options instead.
* A Galapagos penalty that is too small lets an infeasible option win: check the winner
  against every hard constraint before presenting it.
* A coarse-fidelity sweep can rank options wrongly: re-run the top 3 at full fidelity and
  compare the ranking (§2).
* Reducing a multi-objective run to one "best" option hides the trade-off: show the Pareto
  front and let the user choose (§3).
* A weighted sum of unnormalised metrics optimises the metric with the biggest numbers (§3).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
