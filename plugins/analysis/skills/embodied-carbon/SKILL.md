---
name: embodied-carbon
description: "Estimates embodied carbon of buildings from BIM models - scope and life-cycle modules (EN 15978, A1-A3 to C and D), the standards and methods (EN 15804 EPDs, ISO 21930, RICS whole life carbon), choosing factors (product EPDs, generic databases such as ICE, EC3, national data), mapping model materials to factors, a script that calculates kgCO2e from IFC materials and quantities, hotspots and design comparisons, and reporting with assumptions. Use when the user calculates or compares embodied carbon, prepares carbon input for certification, maps BIM materials to EPDs, or reviews a carbon assessment. Not for operational energy (energy-modeling) or certification scoring (green-certification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Embodied carbon

## 1. Fix the scope first

| Decision | Options |
|---|---|
| Life-cycle modules (EN 15978) | A1-A3 product (most common at design stage), A4 transport, A5 construction, B use and replacement, C end of life, D beyond the boundary (report separately) |
| Building parts | Substructure, frame, envelope, internal finishes, services; state what is excluded |
| Method | EN 15978 (the 2026 edition replaces 2011 and aligns with EN 15804+A2; many methods and regulations still cite 2011: state the edition), applied through a method such as the RICS whole life carbon assessment (2nd edition), or the certification's own rules (LEED, EDGE) |
| Reference unit | Total kgCO2e and kgCO2e per m² gross floor area (state which area standard) |

Results are only comparable with the same scope, method and area definition.

## 2. Choose the factors

* **Product EPDs** (EN 15804+A2 or ISO 21930) when the product is known; check the
  validity date, the declared unit and the modules covered.
* **Generic data** at early stages: ICE database (Circular Ecology), EC3 (Building
  Transparency), national databases. ICE moved to v4.0 (December 2024) and v4.1; the free
  ICE *Educational* release (v5.0, June 2026) is for teaching, and project or software use
  needs the paid licence (IC+). Record the database version on every row. Last verified:
  2026-12-17 (circularecology.com).
* **Without a product EPD**, take the generic value for the region and add the
  database's own uplift or a stated contingency, and say so; do not pick the lowest value
  found.
* Keep one factors CSV per project:

  ```csv
  material,unit,factor,density,source,module,biogenic
  Concrete C30*,m3,300,,EPD xxx (2025),A1-A3,
  Concrete C30*,m3,12,,transport estimate,A4,
  Reinforcement steel,kg,1.99,7850,ICE v4.1 (licence checked),A1-A3,
  Glulam*,m3,150,470,EPD yyy,A1-A3,-700
  Glulam*,m3,720,470,EPD yyy,C3-C4,
  ```

  The numbers above are placeholders for the format, not values to use: take every
  factor from its source and record the source on the row. `module` and `biogenic` are
  optional: with `module`, a material has one row per module and the script totals per
  module; `biogenic` (kgCO2e per unit, usually negative) is reported on its own line and
  never added to the total.

## 3. Prepare the model

* Each element has a **material** (or layer set) whose name the factor table can match,
  and **quantities** (`Qto_*BaseQuantities`: NetVolume, areas, weights). See
  `quantity-takeoff` in the construction plugin for exporting quantities.
* Most IFC exports have **no base quantities** unless asked for: in Revit IFC export, tick
  *Property Sets > Export base quantities*; in Bonsai, run the quantity take-off
  calculation before saving. Without them, run the script with `--compute-volume` to take
  each element's volume from its body geometry (slower, and the volume is the gross
  modelled solid, not the net quantity rule of a Qto set).
* Rebar, fixings and services that are not modelled are added by ratio (for example kg
  rebar per m³ concrete), as separate lines with their basis.

## 4. Calculate

```bash
uv run scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400
uv run scripts/carbon_from_ifc.py model.ifc factors.csv --compute-volume --elements-csv elements.csv
uv run scripts/carbon_from_ifc.py model.ifc factors.csv --class IfcWall --class IfcSlab --class IfcColumn
```

The script splits each element's volume between its materials (layer thickness or
constituent fraction), applies the factor by unit (`m3`, `kg` with density, `m2`,
`item`; an `m2` factor takes the whole element area per layer, and the fraction of it per
constituent), and reports totals by module, material (with source) and IFC class, plus
kgCO2e/m² when a floor area is given. Quantities come from `Qto_*` sets first, then other
sets (IFC2X3 `BaseQuantities`), and are converted to m³, m² and kg with the quantity's own
unit or the file's VOLUMEUNIT, AREAUNIT and MASSUNIT. MEP, furnishing and transport
elements are counted when they have a material and a factor; gaps on them are listed as
`not_assessed` (info) unless `--strict`. Only leaf elements are counted: an aggregate such as a
curtain wall, stair, roof or element assembly that has parts is skipped and its parts are
counted (listed as `aggregates_skipped`), so nothing is counted twice. `--elements-csv`
writes one row per element and material (GlobalId, material, quantity, kgCO2e) for
tracing hotspots back to the model. It flags elements with no material, materials with
no factor and elements without the quantity a factor needs (exit code 1). Fix or explain
every finding before reporting.

## 5. Use the result

* **Hotspots:** the few materials (usually concrete, steel, aluminium, glass,
  insulation) that make most of the total; focus design options on them.
* **Compare options** with the same scope and factors: lower-carbon concrete mixes,
  structural grid and span changes, reuse of existing structure, timber or hybrid frames.
* **Benchmarks:** compare per m² with benchmarks of the same building type and scope
  (for example LETI or RIBA targets); state the benchmark source.
* **Certification tools** such as EDGE score materials in their own app with their own
  material library. Use the certification's tool and factors for the credit, and this
  script for design comparisons (versions and credits: `green-certification`).

## 6. Report

Scope and modules, method, model revision, factor table with sources, results by
building part and material, hotspots, assumptions and exclusions, and uncertainty. A
carbon number without its scope and sources cannot be used.

## Units

* Carbon factors are per declared unit (kg, m³, m², piece); the script converts model
  quantities to m³, m² and kg from the file's units (a mm² AREAUNIT or a tonne MASSUNIT is
  handled) and uses the `density` column to go from m³ to kg.

## Pitfalls

* Timber compared on A1-A3 alone looks carbon-negative: EPDs to EN 15804+A2 (EN 16485 for
  wood) declare biogenic uptake as -1 in A1-A3 and its release as +1 in C3/C4. Compare
  bio-based options over A-C and report biogenic carbon as its own line.
* Module D (reuse, recycling, energy recovery credits) is reported separately and never
  subtracted from the A-C total.
* A factor in the wrong declared unit is off by the density or the thickness: check each
  EPD's declared unit (m³, tonne, m² at a stated thickness) and modules before writing it
  in the factors CSV.
* Running the script on the architectural and the structural model and adding the totals
  counts shared slabs, walls and columns twice: assess each element in one model only.
* `--compute-volume` gives the gross modelled solid; say so in the report when Qto sets
  were missing.
