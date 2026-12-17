---
name: mep-calculations
description: "Runs and checks MEP engineering calculations with BIM data - checks of heating and cooling load inputs and results from spaces, airflow and ventilation rates, duct and pipe sizing by velocity and pressure drop (Darcy-Weisbach script with material, fluid and size-list options), critical path pressure loss, electrical loads, cable sizing steps and a voltage drop script, plumbing and drainage flows from fixture units (EN 12056, EN 806, US codes), using Revit systems and spaces correctly, and documenting design criteria. Use when the user sizes ducts or pipes, checks MEP calculations from a model, sets up Revit systems for calculation, or prepares design criteria for MEP. Not for building energy simulation (energy-modeling) or MEP modelling practice (revit-modeling)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# MEP calculations

## 1. Design criteria first

Write a one-page criteria sheet per project and keep calculations consistent with it:

* outdoor and indoor design conditions (temperatures, humidity) from the climate data and
  standards the project uses;
* ventilation rates per person or per area (ASHRAE 62.1, EN 16798, the national code);
* velocity and pressure-drop limits for ducts and pipes, noise criteria per room type;
* electrical: diversity factors, voltage drop limits, cable installation methods;
* plumbing: fixture units and the code used for drainage and water supply.

The criteria come from the codes and the client brief; cite each one. Never take a value
from this skill as a code value.

## 2. Loads from the model

* Spaces (Revit **Spaces**, or IfcSpace) in every conditioned area, matching the rooms,
  with height and occupancy set. Missing or unbounded spaces mean missing loads.
* Constructions with the right thermal properties, and zones grouped by system.
* Revit *Heating and Cooling Loads* or an export (gbXML) to the load tool (HAP, Trace,
  IES, Carrier, EnergyPlus). The load calculation itself runs in that tool; this skill
  checks its inputs and results (steps in [references/methods.md](references/methods.md)).

## 3. Size ducts and pipes

```bash
uv run scripts/mep_sizing.py duct --flow 1200 --flow-unit l/s --max-velocity 6 --max-dp 1.0
uv run scripts/mep_sizing.py pipe --flow 2.5 --flow-unit l/s --max-velocity 2.0 --max-dp 300
uv run scripts/mep_sizing.py batch sections.csv --format json
```

The script uses Darcy-Weisbach with the Swamee-Jain friction factor, and picks the
smallest size from the list that meets both limits. For ducts it also gives the
equivalent rectangular size for `--aspect`. Defaults are for air and water at 20 °C,
galvanised duct and schedule 40 steel pipe. For other cases pass `--material`
(copper, ppr, pvc, galvanised... roughness presets) or `--roughness-mm`, `--density` and
`--viscosity` (kinematic, m²/s; for glycol or hot water), and `--sizes` with the internal
diameters of the pipe series used:

```bash
uv run scripts/mep_sizing.py pipe --flow 1.2 --material ppr --sizes 16.2,20.4,26,32.6,40.8
```

Batch rows accept `Duct`/`PIPE` in any case and
default to l/s when `flow_unit` is empty; errors name the CSV line.

Then:

* add fittings and equipment losses for the **critical path** (index circuit) to get
  fan or pump pressure (steps in [references/methods.md](references/methods.md));
* check noise-sensitive rooms against lower velocities;
* in Revit, set the routing preferences and system types so that the model calculation
  (Revit's own sizing or a plug-in) uses the same criteria, and compare a few sections
  with the script.

## 4. Electrical

* Loads per board from equipment connectors and circuits in the model; apply diversity
  from the criteria.
* Cable size by current-carrying capacity for the installation method, then check
  voltage drop and short-circuit protection against the standard (IEC 60364, national
  code). Step-by-step method: [references/methods.md](references/methods.md).
* Voltage drop (three- or single-phase, copper or aluminium, PVC or XLPE):

  ```bash
  uv run scripts/voltage_drop.py --current 63 --length 85 --size 16 --limit 4
  uv run scripts/voltage_drop.py --power 30 --pf 0.85 --length 120 --limit 4   # smallest size
  uv run scripts/voltage_drop.py --batch circuits.csv --limit 5 --format json
  ```

  In a batch, give catalogue resistances per row (`r_ohm_km` column with `size`);
  `--r-ohm-km` is for a single circuit. The default resistivity is corrected to the
  conductor temperature (copper PVC 0.0206 Ω mm²/m); `--rho iec-annex-g` uses the
  simplified IEC 60364-5-52 Annex G value (1.25 × ρ20, copper 0.0225), about 9 % more drop.

## 5. Plumbing and drainage

* Count fixtures per branch and stack from the plumbing fixture schedule (or
  IfcSanitaryTerminal by type), sum discharge or loading units per section, convert to
  design flow with the code's formula or table (EN 12056-2, EN 806-3, IPC/UPC), then size
  pressure pipes with `mep_sizing.py pipe` and gravity drains from the code tables.
  Method: [references/methods.md](references/methods.md).
* Revit panel schedules show connected and demand loads; check that every device is on
  a circuit.

## 6. Check and document

* Every calculation states inputs, method, standard, result and date, and the model
  revision it came from.
* Spot-check 5-10 % of sections by hand or with the script.
* Calculations are reviewed and signed by the responsible engineer; the model and the
  scripts support that work, they do not certify it.

## Units

* `mep_sizing.py` takes `l/s`, `m3/s`, `m3/h`, `cfm` or `gpm` and reports m/s and Pa/m;
  `voltage_drop.py` takes A or kW, m and mm². Keep units explicit on every result.

## Pitfalls

* `voltage_drop.py` checks voltage drop only: a cable that passes still needs the
  current-carrying capacity (installation method, grouping, ambient) and fault protection
  checks.
* Plant sized from the sum of space peak loads is oversized: terminals use space peaks,
  plant uses the block (coincident) load from the load tool.
* Revit loads come from Spaces, not Rooms: a linked architectural model needs Spaces placed
  in the MEP model; unplaced or unbounded spaces drop their loads without an error.
* Results with 2300 < Re < 4000 carry `"regime": "transitional"`: the friction factor is
  uncertain there, so take the next size.
* Discharge units (EN 12056), loading units (EN 806) and US fixture units are different
  scales: use one code's units and its flow conversion throughout.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
