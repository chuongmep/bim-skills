---
name: embodied-carbon
description: Estimates embodied carbon of buildings from BIM models - scope and life-cycle modules (EN 15978, A1-A3 to C and D), the standards and methods (EN 15804 EPDs, ISO 21930, RICS whole life carbon), choosing factors (product EPDs, generic databases such as ICE, EC3, national data), mapping model materials to factors, a script that calculates kgCO2e from IFC materials and quantities, hotspots and design comparisons, and reporting with assumptions. Use when the user calculates or compares embodied carbon, prepares carbon input for certification, maps BIM materials to EPDs, or reviews a carbon assessment. Not for operational energy (energy-modeling) or certification scoring (green-certification).
---

# Embodied carbon

## 1. Fix the scope first

| Decision | Options |
|---|---|
| Life-cycle modules (EN 15978) | A1-A3 product (most common at design stage), A4 transport, A5 construction, B use and replacement, C end of life, D beyond the boundary (report separately) |
| Building parts | Substructure, frame, envelope, internal finishes, services; state what is excluded |
| Method | RICS whole life carbon (2nd edition), EN 15978, the certification's own rules (LEED, EDGE, LOTUS) |
| Reference unit | Total kgCO2e and kgCO2e per m² gross floor area (state which area standard) |

Results are only comparable with the same scope, method and area definition.

## 2. Choose the factors

* **Product EPDs** (EN 15804+A2 or ISO 21930) when the product is known; check the
  validity date, the declared unit and the modules covered.
* **Generic data** at early stages: ICE database (Circular Ecology), EC3 (Building
  Transparency), national databases. Use conservative values when unsure.
* Keep one factors CSV per project:

  ```csv
  material,unit,factor,density,source
  Concrete C30*,m3,300,,EPD xxx (2025, A1-A3)
  Reinforcement steel,kg,1.99,7850,ICE v3.0 UK average
  Mineral wool,kg,1.28,30,ICE v3.0
  ```

  The numbers above are placeholders for the format, not values to use: take every
  factor from its source and record the source on the row.

## 3. Prepare the model

* Each element has a **material** (or layer set) whose name the factor table can match,
  and **quantities** (`Qto_*BaseQuantities`: NetVolume, areas, weights). See
  `quantity-takeoff` in the construction plugin for exporting quantities.
* Rebar, fixings and services that are not modelled are added by ratio (for example kg
  rebar per m³ concrete), as separate lines with their basis.

## 4. Calculate

```bash
uv run scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400
```

The script splits each element's volume between its materials (layer thickness or
constituent fraction), applies the factor by unit (`m3`, `kg` with density, `m2`,
`item`), and reports totals by material (with source) and by IFC class, plus kgCO2e/m²
when a floor area is given. It flags elements with no material, materials with no
factor and elements without the quantity a factor needs (exit code 1). Fix or explain
every finding before reporting.

## 5. Use the result

* **Hotspots:** the few materials (usually concrete, steel, aluminium, glass,
  insulation) that make most of the total; focus design options on them.
* **Compare options** with the same scope and factors: lower-carbon concrete mixes,
  structural grid and span changes, reuse of existing structure, timber or hybrid frames.
* **Benchmarks:** compare per m² with benchmarks of the same building type and scope
  (for example LETI or RIBA targets); state the benchmark source.

## 6. Report

Scope and modules, method, model revision, factor table with sources, results by
building part and material, hotspots, assumptions and exclusions, and uncertainty. A
carbon number without its scope and sources cannot be used.

## Units

* Carbon factors are per declared unit (kg, m³, m², piece); convert quantities to the
  factor's unit, including density for kg.
* General unit checks: `cad-interop`.
