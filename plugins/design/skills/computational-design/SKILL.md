---
name: computational-design
description: "Plans computational design studies for AEC - framing the design problem as parameters, rules and metrics, parametric massing and facade panelisation, design-space exploration and optimisation (Galapagos and multi-objective solvers), rationalisation for fabrication (panel types, planarity, curvature), and recording options so the chosen design can be traced and handed to BIM. Use when the user wants to explore design options, optimise a massing or facade, rationalise a free-form surface, or set up a parametric study. Not for Grasshopper wiring and data trees (grasshopper), RhinoCommon code (rhino-api) or pushing results into Revit (rhino-inside-revit)."
license: MIT
---

# Computational design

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
  output, following the `grasshopper` skill.
* Keep the analysis simple enough for hundreds of runs: a coarse mesh and grid for
  daylight, area takeoffs instead of full detail.
* Daylight and energy: Ladybug Tools in Grasshopper (Honeybee-Radiance for daylight,
  Honeybee-Energy with EnergyPlus/OpenStudio for energy). Run the sweep at low fidelity
  (coarse grid, few ambient bounces, simplified zoning), then re-run the top 3 options at
  full fidelity and report the difference; if the ranking changes, the coarse metric is
  not good enough.

## 3. Explore and optimise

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

* Record **every** run: the parameters, the metrics, a screenshot or a geometry
  reference, in CSV or Excel, or in Speckle (one commit per option).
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

## 5. Hand over

* Store the chosen option's parameter set with a name and a date, beside the definition.
* Bake it and hand it over with the checklist in `rhino-api` (Handover to BIM). Send it
  to Revit (`rhino-inside-revit`), IFC or Speckle.
* Write a short study report with the `document-writer` skill, or a deck with
  `presentation-deck`. Include the question, the method, the options and metrics, and
  the recommendation.

## Pitfalls

* Options that fail a hard constraint, dropped in silence, hide where the feasible region
  ends: check the constraints first and mark failing options instead.
* A Galapagos penalty that is too small lets an infeasible option win: check the winner
  against every hard constraint before presenting it.
* A coarse-fidelity sweep can rank options wrongly: re-run the top 3 at full fidelity and
  compare the ranking (§2).
* Reducing a multi-objective run to one "best" option hides the trade-off: show the Pareto
  front and let the user choose (§3).
* A run without a fixed random seed cannot be reproduced: set it, and record it with the
  parameters.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
