---
name: mep-calculations
description: "Runs and checks MEP engineering calculations with BIM data - checks of heating and cooling load inputs and results from spaces, ventilation rates, duct and pipe sizing by velocity and pressure drop (Darcy-Weisbach script with material, water temperature and size-list options), critical path and balancing (script), electrical loads, cable sizing steps, voltage drop and short-circuit withstand scripts, drainage design flow from discharge units (EN 12056-2 script), water supply units (EN 806, US codes), Revit systems and spaces, and design criteria sheets. Use when the user sizes ducts, pipes or cables, checks MEP calculations from a model, finds the index circuit or fan and pump duty, sets up Revit systems for calculation, or prepares MEP design criteria. Not for building energy simulation (energy-modeling), MEP modelling practice (revit-modeling) or lighting design (daylight-solar and electric lighting tools)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# MEP calculations

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Design criteria first

Write a one-page criteria sheet per project and keep calculations consistent with it:

* outdoor and indoor design conditions (temperatures, humidity) from the climate data and
  standards the project uses;
* ventilation rates per person or per area (ASHRAE 62.1, EN 16798, the national code);
* velocity and pressure-drop limits for ducts and pipes, noise criteria per room type;
* electrical: diversity factors, voltage drop limits from the origin, installation methods;
* plumbing: fixture units, frequency factor K and the code used for drainage and supply;
* margins and safety factors (fan and pump duty, plant), stated once.

The criteria come from the codes and the client brief; cite each one. Never take a value
from this skill as a code value. Step-by-step methods for every section below, with the
engineering rules behind them: [references/methods.md](references/methods.md). Read it
before checking a load calculation, a critical path, a cable or a drainage stack.

## 2. Loads from the model

* Spaces (Revit **Spaces**, or IfcSpace) in every conditioned area, matching the rooms,
  with height and occupancy set. Missing or unbounded spaces mean missing loads.
* Constructions with the right thermal properties, and zones grouped by system.
* Revit *Heating and Cooling Loads* or an export (gbXML) to the load tool (HAP, Trace,
  IES, Carrier, EnergyPlus). The load calculation runs in that tool; this skill checks
  its inputs and results.

## 3. Size ducts and pipes

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py duct --flow 1200 --flow-unit l/s --max-velocity 6 --max-dp 1.0
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py pipe --flow 2.5 --flow-unit l/s --max-velocity 2.0 --max-dp 300
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py pipe --flow 1.2 --material ppr --sizes 16.2,20.4,26,32.6,40.8
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py pipe --flow 3 --fluid water-80c          # heating water
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/mep_sizing.py batch sections.csv --format json
```

Darcy-Weisbach with the Swamee-Jain friction factor; it picks the smallest size from the
list that meets both limits, and for ducts the equivalent rectangular size for
`--aspect`. Defaults: air and water at 20 °C, galvanised duct, schedule 40 steel pipe.
Override with `--material` (roughness presets), `--roughness-mm`, `--fluid` (water at 7,
20, 50 or 80 °C), `--density` and `--viscosity` (glycol: from the product data sheet),
and `--sizes` with the internal diameters of the series used. In a batch these apply to
every row: keep ducts and pipes in separate batches when you use them.

Then find the **critical path** (index circuit), the fan or pump duty and the surplus
each branch must balance, from a section tree (`id,parent,flow,length,diameter_mm,
sum_zeta,equip_pa`; for rectangular ducts give `width_mm,height_mm`, so that fitting losses
use the real velocity, not that of the equivalent diameter):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/critical_path.py sections.csv --system duct --margin 10
```

Check noise-sensitive rooms against lower velocities, and in Revit set routing
preferences and system types so Revit's own sizing uses the same criteria; compare a few
sections with the scripts.

## 4. Electrical

* Loads per board from equipment connectors and circuits in the model; apply diversity
  from the criteria. Revit panel schedules show connected and demand loads: check that
  every device is on a circuit.
* Cable size by current-carrying capacity for the installation method, then voltage
  drop and short-circuit withstand (IEC 60364 approach in the methods file).
* Voltage drop (three- or single-phase, copper or aluminium, PVC or XLPE):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/voltage_drop.py --current 63 --length 85 --size 16 --limit 4
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/voltage_drop.py --power 30 --pf 0.85 --length 120 --limit 4   # smallest size
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/voltage_drop.py --batch circuits.csv --limit 5 --format json
  ```

  Without a size, `--limit` is required. In a batch, `--phases`, `--voltage`, `--pf`,
  `--conductor` and `--insulation` fill the empty cells; give catalogue resistances per row
  (`r_ohm_km` with `size`), `--r-ohm-km` is for a single circuit. The default resistivity is corrected to the conductor
  temperature (copper PVC 0.0206 Ω mm²/m); `--rho iec-annex-g` uses the simplified IEC
  60364-5-52 Annex G value (1.25 × ρ20, copper 0.0225), about 9 % more drop. The limit
  applies from the origin of the installation: add the feeder and sub-main drops to the
  final circuit before comparing.
* Short-circuit withstand of a conductor (k from the standard's table for the cable):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/adiabatic_check.py --fault-ka 6 --time 0.4 --size 16 --k 115
  ```

## 5. Plumbing and drainage

Count fixtures per branch and stack from the plumbing fixture schedule (or
IfcSanitaryTerminal by type), sum discharge or loading units per section, convert to
design flow, then size pressure pipes with `mep_sizing.py pipe` and gravity drains from
the code tables. For EN 12056-2, give the section tree and each fixture's DU from the
standard's table for the system type; the script applies `K * sqrt(sum DU)`, the
largest-appliance minimum and continuous flows:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/fixture_flow.py fixtures.csv --k 0.5      # section,parent,fixture,count,du
```

## 6. Check and document

* Every calculation states inputs, method, standard and edition, result, date and the
  model revision it came from.
* Spot-check 5-10 % of sections by hand or with the scripts.
* Calculations are reviewed and signed by the responsible engineer; the model and the
  scripts support that work, they do not certify it.

## Limits

* `mep_sizing.py` sizes one straight section; it does not add fittings, balance a network
  or do static-regain sizing. Swamee-Jain is within 1-3 % of Colebrook-White in
  turbulent flow (worst near Re 4000); roughness uncertainty (ageing, scale) is far larger than that.
* `critical_path.py` sums friction, fittings (from the given zeta) and equipment losses;
  it does not model duct leakage, system effect at fan connections or diversity of
  flows: add them as `equip_pa` or adjust the flows.
* `voltage_drop.py` uses resistivity unless catalogue R is given; for large conductors
  reactance and skin effect matter, so give catalogue R and X. Neither electrical script
  checks current-carrying capacity, grouping, fault loop impedance or discrimination.
* `fixture_flow.py` carries no DU table and no rainwater: both come from the project.
* Units: `mep_sizing.py` takes l/s, m³/s, m³/h, cfm or gpm and reports m/s and Pa/m;
  `voltage_drop.py` takes A or kW, m and mm². General unit rules: `ifc`.

## Pitfalls

* Plant sized from the sum of space peak loads is oversized: terminals use space peaks,
  plant uses the block (coincident) load from the load tool.
* Revit loads come from Spaces, not Rooms: a linked architectural model needs Spaces placed
  in the MEP model; unplaced or unbounded spaces drop their loads without an error.
* Results with 2300 < Re < 4000 carry `"regime": "transitional"`: the friction factor is
  uncertain there, so take the next size.
* Discharge units (EN 12056), loading units (EN 806) and US fixture units are different
  scales: use one code's units and its flow conversion throughout.

## Resources and evals

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
Output-quality test cases: [evals/evals.json](evals/evals.json).
