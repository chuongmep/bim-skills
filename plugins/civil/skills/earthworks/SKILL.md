---
name: earthworks
description: "Calculates and plans earthworks with surfaces - existing ground and design surfaces (TIN from survey, corridor and grading), cut and fill volumes by grid or TIN-to-TIN and by average end area, a script that computes cut and fill between two LandXML surfaces within a boundary polygon, with swell and compaction factors and a per-cell CSV for heatmaps, material balance and mass haul, topsoil, unsuitable material and benching, staging, and checking volumes against survey for payment. Use when the user computes cut and fill, balances earthworks, prepares a mass haul or earthworks quantities, or checks contractor volumes. Not for designing alignments and corridors (alignment-corridor) or general quantity takeoff of buildings (quantity-takeoff in construction)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Earthworks

## 1. Surfaces first

* **Existing ground (EG):** from a recent survey (points, breaklines, boundary), with
  date and accuracy. Check for spikes and holes before using it.
* **Design (FG):** corridor, grading and platform surfaces combined into one final
  surface.
* Both surfaces in the same coordinates, units and height datum (`gis-bim`).

## 2. Volume methods

| Method | Use | Notes |
|---|---|---|
| Grid sampling | Quick checks, any two surfaces | Precision improves with smaller cells |
| TIN-to-TIN (composite volume surface) | Design and payment quantities | Standard in civil tools |
| Average end area (cross sections) | Linear works, contract measurement by section | Depends on section spacing; add prismoidal correction if required |

Agree the method for payment in the contract; report volumes with the method.

## 3. Compute cut and fill

```bash
uv run scripts/cut_fill.py existing.xml design.xml --cell 1.0
uv run scripts/cut_fill.py site.xml site.xml --existing-surface EG --design-surface FG \
    --swell 1.25 --fill-factor 1.10
uv run scripts/cut_fill.py eg.xml fg.xml --boundary stage1.csv --grid-csv cells.csv
```

Samples both TIN surfaces on a grid and reports compared area, cut (bank), fill
(compacted), `fill_minus_cut`, cut loose volume for haulage (`--swell`), bank volume
needed for the fill (`--fill-factor`) and `balance` = cut bank - fill bank needed
(positive = surplus). Factors come from the geotechnical report, not from defaults.

* `--boundary` is a CSV of `easting,northing` vertices (the contract, stage or payment
  limit).
  The script reports the boundary polygon area beside the compared area: cells are kept
  by their centre point, so the two differ by up to about a cell along the edge (more where
  the surfaces do not cover the boundary). Use a smaller cell when the difference matters.
* `--strip-depth 0.3` removes topsoil from the existing ground over the compared area,
  reports it as `topsoil_strip`, and computes cut and fill from the stripped ground.
  Other materials (unsuitable, rock) need their own surfaces: run the script per layer.
* `--grid-csv` writes `easting,northing,dz` per cell for a cut/fill heatmap.
* Pure Python: about a million cells take tens of seconds. Pick the cell so that
  area / cell² stays near that, or split by boundary.

Mass haul is not scripted: take cut and fill per station interval from the civil
software's section volumes (average end area) and accumulate them along the alignment.
Compare the result with the civil software's TIN-to-TIN volume; a difference of
more than a few percent means a surface or boundary problem.

## 4. Balance and haul

* Separate the materials: topsoil strip (reused for landscaping), unsuitable material
  (to disposal), rock, and suitable fill. Volumes of each come from the ground model and
  investigation.
* **Mass haul diagram:** cumulative volume along the alignment; balance points show where
  cut can feed fill; free-haul and overhaul distances from the contract.
* Minimise import and disposal; check haul routes and stockpile areas with
  `site-logistics` (construction plugin).

## 5. Staging and control

* Stage surfaces (bulk excavation, formation, temporary works) for 4D and progress.
* Survey during the works (drone or GNSS) and recompute volumes against the design and
  the previous survey for progress and payment (`progress-tracking`).
* Keep each volume report with the surfaces, their dates, the method, the factors and
  the command used, so it can be rerun and audited.

## Units

* The script reads `linearUnit` from each file's `Units` element, stops if they differ
  and reports volumes in that unit cubed (m³ or ft³; convert to yd³ explicitly). Both
  surfaces must also use the same vertical datum.

## Pitfalls

* Measuring to the finished road top instead of formation (subgrade) level under-reports
  cut by the pavement thickness: use the subgrade surface where volumes are measured to
  formation.
* Without `--boundary` the script compares the overlap of the two surfaces' extents, which
  is rarely the payment area.
* Bank, loose and compacted volumes are not comparable: never balance cut bank against
  fill compacted directly; use `balance` with factors from the geotechnical report.
* Spikes and holes in the survey TIN become false cut or fill: check the existing ground
  (and the `--grid-csv` heatmap) before reporting.
