---
name: embodied-carbon
description: "Estimates embodied (upfront and whole-life) carbon of buildings from BIM models - scope and life-cycle modules (EN 15978, A1-A3 to C and D), EPDs (EN 15804+A2, ISO 21930) and which GWP indicator to use, generic databases (IC+, EC3) and their licences, mapping model materials to factors, a script that calculates kgCO2e from IFC materials and quantities and a factor-table checker, hotspots, uncertainty and design comparisons, and reporting. Use when the user calculates or compares embodied carbon, GWP or a WLCA, maps BIM materials to EPDs, checks a factor table, prepares carbon input for LEED, BREEAM or EDGE, or reviews a carbon number from One Click LCA, Tally or similar tools. Not for operational energy (energy-modeling) or certification scoring and credit rules (green-certification)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Embodied carbon

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Fix the scope first

| Decision | Options |
|---|---|
| Life-cycle modules (EN 15978) | A1-A3 product, A4 transport, A5 construction (site energy and material waste), B use and replacement (B4 from service lives), C end of life, D beyond the boundary (D1 reuse, recycling and recovery, D2 exported utilities; reported separately). EN 15978:2026 adds B8 (users' activities, optional), D1 and D2, and A5.1 for deconstruction of existing works in a refurbishment. The D1/D2 wording here is a summary that was not checked against the standard: use its definitions |
| Result type | **Upfront** (A1-A5; most targets; LEED v5 MRp2 asks A1-A3 only) or **whole life** (A-C, plus D apart). Say which one every number is |
| Building parts | Substructure, frame, envelope, internal finishes, services; state what is excluded |
| Method | EN 15978 (the 2026 edition supersedes 2011 and aligns with EN 15804+A2; conflicting national standards go by March 2028, and many methods still cite 2011: state the edition. Foreword read, last verified: 2026-12-19), applied through a method such as the RICS whole life carbon assessment (2nd edition), or the certification's own rules (LEED, BREEAM, EDGE: `green-certification`) |
| Reference unit | Total kgCO2e and kgCO2e per m² gross floor area (state which area standard) |

Results are only comparable with the same scope, method, factors and area definition.
CEN published EN 15978:2026 in March 2026; whether it adds or renames modules is unverified:
read the edition before citing module definitions. Last verified: 2026-12-17 (CEN news
page, BSI listing).

## 2. Choose the factors

* **Product EPDs** (EN 15804+A2 or ISO 21930) when the product is known; check the
  validity date, the declared unit, the modules covered and the plant and period it
  averages. Use the actual supplier's EPD at construction stage and keep the design-stage
  generic value as the baseline.
* **One GWP indicator in `factor`, and say which.** For EN 15804+A2 EPDs put GWP-fossil +
  GWP-luluc (or GWP-GHG where the EPD gives it) in `factor` and GWP-biogenic in `biogenic`.
  Never put GWP-total in `factor` and biogenic again in `biogenic`: that counts the uptake
  twice. Do not mix EN 15804+A1 and +A2 EPDs in one comparison without saying so (A1 has
  no fossil/biogenic split).
* **Generic data** at early stages: EC3 (Building Transparency), national databases, IC+
  (Circular Ecology, paid). Record the database, version and licence on every row.
* **Do not use ICE v4.1 or older in project work:** Circular Ecology permits no use of the
  v4.1 data after 30 September 2026, and v4.0 licences ended on their own dates. ICE
  Educational v5.0 is for teaching and reference only. Professional use needs an IC+
  licence, EPDs or another licensed database; IC+ factors must not be published, so keep
  them out of shared CSV files. Last verified: 2026-12-19 (circularecology.com).
* **Without a product EPD**, take the generic value for the region with the database's
  own uplift or a stated contingency; never the lowest value found.
* Keep one factors CSV per project:

  ```csv
  material,unit,factor,density,source,module,biogenic
  Concrete C30*,m3,300,,EPD EXAMPLE-01 (fictional) GWP-fossil,A1-A3,
  Concrete C30*,m3,12,,transport estimate 50 km,A4,
  Reinforcement steel,kg,1,7850,EPD EXAMPLE-02 (fictional) GWP-fossil,A1-A3,
  Reinforcement steel,kg,-0.5,7850,EPD EXAMPLE-02 (fictional) GWP-fossil,D1,
  Glulam*,m3,150,470,EPD EXAMPLE-03 (fictional) GWP-fossil,A1-A3,-700
  Glulam*,m3,30,470,EPD EXAMPLE-03 (fictional) GWP-fossil,C3-C4,700
  ```

  The numbers and EPDs are invented to show the format, not values to use. With `module`, a
  material has one row per module; `biogenic` (kgCO2e per unit: uptake negative in A1-A3,
  release positive in C3-C4) is reported on its own line and never added to the total.
* **A5 waste:** multiply the A1-A3 factor by the material's waste rate as an A5 row
  (factor x waste) and add site energy; leaving it out understates upfront carbon.
* Check the table before every run (unit, density for `kg`, patterns that hide each
  other, duplicate or missing modules, empty sources, positive A1-A3 biogenic, model
  materials no pattern matches):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/embodied-carbon/scripts/factors_check.py factors.csv --model model.ifc
  ```

## 3. Prepare the model

* Each element has a **material** (or layer set) whose name the factor table can match,
  and **quantities** (`Qto_*BaseQuantities`: NetVolume, areas, weights). Exporting
  quantities: `quantity-takeoff`.
* Most IFC exports have **no base quantities** unless asked for: in Revit IFC export, tick
  *Property Sets > Export base quantities*; in Bonsai, run the quantity take-off
  calculation before saving. Without them, `--compute-volume` takes each element's volume
  from its body geometry (slower; the gross modelled solid, not the net Qto rule).
* Rebar, fixings and services that are not modelled are added by ratio as separate rows
  with their basis. Rebar ratio differs by element type (slabs, columns, walls, footings)
  and is a large lever: use the structural engineer's ratios, not one building-wide value.

## 4. Calculate

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/embodied-carbon/scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/embodied-carbon/scripts/carbon_from_ifc.py model.ifc factors.csv --compute-volume --elements-csv elements.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/embodied-carbon/scripts/carbon_from_ifc.py model.ifc factors.csv --class IfcWall --class IfcSlab --class IfcColumn
```

The script splits each element's volume between its materials (layer thickness or
constituent fraction), applies the factor by unit (`m3`, `kg` with density, `m2`, `item`),
converts quantities to m³, m² and kg with the quantity's own unit or the file's units,
and reports totals by module, material (with the source of each module) and IFC class,
plus kgCO2e/m² with `--floor-area`. Only leaf elements are counted: an aggregate (curtain
wall, stair, roof, assembly) with parts is skipped and its parts counted. Findings (exit 1):
no material, no factor, no quantity for the factor's unit, `assumed-split` and
`fraction-sum` (constituent fractions that do not add up to 1). Constituent sets without
fractions, material lists and profile sets are split equally (`assumed-split`): replace
that guess with real shares, above all for windows, doors and curtain wall parts. Warning `module-gap`: a material
lacks a module other materials have, so that module's total is short. MEP, furnishing and
transport gaps are `not_assessed` (info) unless `--strict`. `--elements-csv` writes one
row per element, material and module for tracing hotspots. Fix or explain every finding.

## 5. Use the result

* **Hotspots:** the few materials (usually concrete, steel, aluminium, glass,
  insulation) that make most of the total; LEED v5 MRp2 asks for the top three.
* **Compare options** with the same scope and factors: lower-carbon concrete mixes,
  grid and span changes, reuse of existing structure, timber or hybrid frames.
* **Uncertainty:** at concept stage generic factors and modelled quantities are coarse.
  Report a range or a sensitivity on the top three materials (for example the concrete
  mix factor from the database's low to high value) instead of one figure, and give
  results to two significant figures.
* **Benchmarks:** compare per m² with benchmarks of the same building type, scope and
  modules (for example LETI or RIBA targets); state the benchmark source.
* **Certification tools** such as EDGE score materials in their own app with their own
  library: use that tool for the credit and this script for design comparisons.

## 6. Report

Scope, modules and result type, method and edition, model revision and date, factor
table with sources and GWP indicator, results by building part, material and module,
hotspots, biogenic carbon and module D on their own lines, assumptions, exclusions and
uncertainty. A carbon number without its scope and sources cannot be used.

## Limits

* The script multiplies quantities by factors. It does not choose factors, model A4
  distances, A5 site energy, B4 replacements or C scenarios: give them as rows with a
  `module`.
* It cannot see what is not modelled (rebar, fixings, MEP, finishes, temporary works):
  those come from ratios, and the report must say so.
* An `m2` factor takes the element's whole side area for each layer: check that the
  EPD's declared thickness matches the layer.
* Materials match by name pattern. A model with generic names (`Default`, `Concrete`)
  gives a confident but meaningless total; `factors_check.py --model` lists them.
* `--compute-volume` gives the gross modelled solid, overlaps included.
* Units: the general rules for IFC units and SI output are in `ifc`.

## Pitfalls

* Timber on A1-A3 alone looks carbon-negative: EN 15804+A2 (EN 16485 for wood) declares
  biogenic uptake as -1 in A1-A3 and its release as +1 in C3/C4. Compare bio-based
  options over A-C.
* Module D (reuse, recycling, energy recovery credits) is never subtracted from A-C.
  `D`, `D1` and `D2` rows are valid in the factors table, negative factors included, and
  are totalled apart; a label that mixes D with A-C is refused, and `factors_check.py`
  reports negative A-C factors.
* A factor in the wrong declared unit is off by the density or the thickness: check each
  EPD's declared unit (m³, tonne, m² at a stated thickness) before writing it in the CSV.
* Adding the architectural and the structural model's totals counts shared slabs, walls
  and columns twice: assess each element in one model only.

## Evals

Output-quality test cases for this skill: [evals/evals.json](evals/evals.json).
