---
name: mep-calculations
description: Runs and checks MEP engineering calculations with BIM data - heating and cooling loads from spaces, airflow and ventilation rates, duct and pipe sizing by velocity and pressure drop (with a Darcy-Weisbach sizing script), critical path pressure loss, electrical loads, cable sizing and voltage drop checks, plumbing and drainage sizing by fixture units, using Revit systems and spaces correctly, and documenting design criteria. Use when the user sizes ducts or pipes, checks MEP calculations from a model, sets up Revit systems for calculation, or prepares design criteria for MEP. Not for building energy simulation (energy-modeling) or MEP modelling practice (revit-modeling).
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
  IES, Carrier, EnergyPlus). Check the results per space against benchmarks (W/m²).

## 3. Size ducts and pipes

```bash
uv run scripts/mep_sizing.py duct --flow 1200 --flow-unit l/s --max-velocity 6 --max-dp 1.0
uv run scripts/mep_sizing.py pipe --flow 2.5 --flow-unit l/s --max-velocity 2.0 --max-dp 300
uv run scripts/mep_sizing.py batch sections.csv --format json
```

The script uses Darcy-Weisbach with the Swamee-Jain friction factor, and picks the
smallest size from the list that meets both limits. For ducts it also gives the
equivalent rectangular size for an aspect ratio. Defaults are for air and water at
20 °C, galvanised duct and schedule 40 steel pipe; change the fluid, roughness and size
list in the script for other materials (copper, PPR, PVC) or fluids (glycol).

Then:

* add fittings and equipment losses for the **critical path** (index circuit) to get
  fan or pump pressure;
* check noise-sensitive rooms against lower velocities;
* in Revit, set the routing preferences and system types so that the model calculation
  (Revit's own sizing or a plug-in) uses the same criteria, and compare a few sections
  with the script.

## 4. Electrical

* Loads per board from equipment connectors and circuits in the model; apply diversity
  from the criteria.
* Cable size by current-carrying capacity for the installation method, then check
  voltage drop and short-circuit protection against the standard (IEC 60364, national
  code).
* Revit panel schedules show connected and demand loads; check that every device is on
  a circuit.

## 5. Check and document

* Every calculation states inputs, method, standard, result and date, and the model
  revision it came from.
* Spot-check 5-10 % of sections by hand or with the script.
* Calculations are reviewed and signed by the responsible engineer; the model and the
  scripts support that work, they do not certify it.

## Units

* Keep flow, pressure and power units explicit (L/s vs m³/h, Pa vs kPa, W vs kW) and
  convert at input; state units on every result.
* General unit checks: `cad-interop`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
