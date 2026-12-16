---
name: earthworks
description: Calculates and plans earthworks with surfaces - existing ground and design surfaces (TIN from survey, corridor and grading), cut and fill volumes by grid or TIN-to-TIN and by average end area, a script that computes cut and fill between two LandXML surfaces with swell and compaction factors, material balance and mass haul, topsoil, unsuitable material and benching, staging, and checking volumes against survey for payment. Use when the user computes cut and fill, balances earthworks, prepares a mass haul or earthworks quantities, or checks contractor volumes. Not for designing alignments and corridors (alignment-corridor) or general quantity takeoff of buildings (quantity-takeoff in construction).
---

# Earthworks

## 1. Surfaces first

* **Existing ground (EG):** from a recent survey (points, breaklines, boundary), with
  date and accuracy. Check for spikes and holes before using it.
* **Design (FG):** corridor, grading and platform surfaces combined into one final
  surface, including subgrade (not the finished road top) where volumes are measured to
  formation level.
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
```

Samples both TIN surfaces on a grid and reports compared area, cut (bank), fill
(compacted), cut loose volume for haulage (`--swell`), bank volume needed for the fill
(`--fill-factor`) and the balance. Factors come from the geotechnical report, not from
defaults. Compare the result with the civil software's TIN-to-TIN volume; a difference of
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

* Both surfaces must use the same units and vertical datum; volumes come out in cubic
  drawing units, so convert m³ vs yd³ explicitly and state bulking or shrinkage factors
  separately.
* General unit checks: `cad-interop`.
