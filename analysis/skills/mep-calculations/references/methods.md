# MEP calculation methods

Methods only. Design values (limits, unit counts, factors) come from the code the project
uses: cite it, never this file.

## Heating and cooling load check

The load tool does the calculation; check what went in and what came out:

1. Inputs: every conditioned room has a space with the right height, use and occupancy;
   constructions carry the specified U-values and glazing SHGC; design conditions, internal
   gains and ventilation rates match the criteria sheet.
2. Results per space: W/m² and, for cooling, m²/kW, compared with the benchmark source the
   project names (CIBSE Guide A, ASHRAE Fundamentals, the firm's own past projects). Outliers
   by a factor of two usually mean a missing space boundary, a wrong use type or glazing.
3. Totals: block load below the sum of space peaks (diversity), and the plant selection
   matches the block load plus the stated margin.

## Critical path (index circuit) pressure loss

1. Draw the system as a tree of sections (flow, length, size) from the model: Revit
   *System Inspector* or the duct/pipe schedules, or IfcDistributionSystem members.
2. For each section: friction `dp_f = R * L` (R in Pa/m from `mep_sizing.py`) plus fitting
   losses `dp_k = sum(zeta) * rho * v^2 / 2` (zeta from the fitting tables of ASHRAE
   Fundamentals duct and pipe chapters (ch. 21-22 in the 2021 edition; the 2025 numbering
   is unverified), CIBSE Guide C, or the manufacturer).
3. Add equipment and terminal losses (coils, filters at mid-life or dirty, valves, diffusers,
   strainers) from product data.
4. The critical path is the route from the fan or pump to the terminal with the largest sum.
   Fan or pump duty = that sum plus the agreed margin. Balancing valves or dampers on the
   other branches absorb their surplus pressure.
5. Verify: the total on the critical path equals the selected duty; the branch with the
   least loss needs the largest balancing setting. `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/critical_path.py` does steps
   2-5 from a section table.

Often missed on the critical path: duct leakage (by the specified airtightness class) and
system effect at fan inlets and outlets add pressure that fitting tables do not show;
filters are sized at their design (dirty) pressure drop, not clean. A rectangular duct of
the same equivalent diameter as a round one carries the same flow at the same friction
but at a lower velocity, so its fitting losses need the real velocity (`width_mm,height_mm` in
`critical_path.py`): check noise against the velocity, cost and insulation against the
perimeter. Compared with water at 20 °C, the kinematic viscosity is about half at
60 °C and about a third at 80 °C, so the friction of hot water is lower; glycol mixtures are more viscous and denser.

## Cable sizing (IEC 60364-5-52 approach)

1. Design current I_b from the load (diversity from the criteria sheet).
2. Protective device rating I_n >= I_b.
3. Current-carrying capacity I_z of the cable for its installation method (reference method
   A1...G in the standard's tables), corrected for ambient temperature, grouping and soil
   resistivity: I_z >= I_n (and the overload condition of IEC 60364-4-43).
4. Voltage drop at I_b within the project limit: `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/voltage_drop.py`.
   Formula: three-phase `dU = sqrt(3) * I * L * (R cos(phi) + X sin(phi))`,
   single-phase `dU = 2 * I * L * (R cos(phi) + X sin(phi))`.
   IEC 60364-5-52 Annex G (informative) gives 3 % lighting / 5 % other uses from a public LV
   supply, and 6 % / 8 % from a private supply; the national code may differ.
5. Short-circuit: the cable withstands the fault energy (k^2 S^2 >= I^2 t;
   `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/adiabatic_check.py`, with the device's let-through I^2 t for fast devices) and
   the fault loop impedance lets the device disconnect in time (IEC 60364-4-41).
6. Take the largest section from steps 3-5.

Rules that change the answer:

* The voltage drop limit applies from the origin of the installation to the load: add the
  upstream feeder and sub-main drops to the final circuit's drop before comparing.
* Motors: check the voltage dip at starting (direct-on-line starting current is several
  times the rated current; take it from the motor data) against the tolerance of the
  motor and of other loads on the board, not only the running drop.
* Loads rich in third harmonics (LED drivers, IT equipment, variable speed drives) load
  the neutral of a four-core cable; with a high third-harmonic share, size the cable on
  the neutral current (IEC 60364-5-52 gives reduction factors for this; check the clause
  of the edition used).
* Large conductors: reactance and skin effect matter, so use catalogue R and X instead of
  resistivity.

## Drainage and water supply by fixture units

| System | Unit | Flow from units |
|---|---|---|
| EN 12056-2 drainage | discharge unit DU (l/s) per appliance | `Q_ww = K * sqrt(sum DU)`; K about 0.5 (dwellings, offices), 0.7 (hospitals, schools, hotels, restaurants), 1.0 (public toilets, showers), 1.2 (special, e.g. laboratories) |
| EN 806-3 water supply | loading unit LU (1 LU = 0.1 l/s) | design flow read from the standard's LU-to-flow table, then pipe size per material |
| US plumbing codes (IPC, UPC) | DFU (drainage), WSFU (supply) | pipe size from the code's DFU tables; supply demand from the WSFU (Hunter) curve |
| Other national codes | as the code defines | the code's own tables for the building type |

EN 12056-2: when `K * sqrt(sum DU)` is smaller than the largest single appliance DU on the
section, the design flow is that largest DU (one WC or a floor gully alone still has to
flow). Add continuous flows (pumps, cooling, process) and rainwater on combined systems
on top of `Q_ww`. `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/mep-calculations/scripts/fixture_flow.py` applies both rules per section.

Steps: count fixtures per stack and branch from the model (plumbing fixture schedule, or
IfcSanitaryTerminal / IfcFlowTerminal by type), sum units per section, convert to flow,
size (`mep_sizing.py pipe` for pressure pipes; code tables and fill ratio for gravity
drainage), then check stack capacity and venting against the code.
