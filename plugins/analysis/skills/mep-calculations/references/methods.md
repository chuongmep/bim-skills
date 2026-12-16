# MEP calculation methods

Methods only. Design values (limits, unit counts, factors) come from the code the project
uses: cite it, never this file.

## Critical path (index circuit) pressure loss

1. Draw the system as a tree of sections (flow, length, size) from the model: Revit
   *System Inspector* or the duct/pipe schedules, or IfcDistributionSystem members.
2. For each section: friction `dp_f = R * L` (R in Pa/m from `mep_sizing.py`) plus fitting
   losses `dp_k = sum(zeta) * rho * v^2 / 2` (zeta from the fitting tables of ASHRAE
   Fundamentals ch. 21-22, CIBSE Guide C, or the manufacturer).
3. Add equipment and terminal losses (coils, filters at mid-life or dirty, valves, diffusers,
   strainers) from product data.
4. The critical path is the route from the fan or pump to the terminal with the largest sum.
   Fan or pump duty = that sum plus the agreed margin. Balancing valves or dampers on the
   other branches absorb their surplus pressure.
5. Verify: the total on the critical path equals the selected duty; the branch with the
   least loss needs the largest balancing setting.

## Cable sizing (IEC 60364-5-52 approach)

1. Design current I_b from the load (diversity from the criteria sheet).
2. Protective device rating I_n >= I_b.
3. Current-carrying capacity I_z of the cable for its installation method (reference method
   A1...G in the standard's tables), corrected for ambient temperature, grouping and soil
   resistivity: I_z >= I_n (and the overload condition of IEC 60364-4-43).
4. Voltage drop at I_b within the project limit: `scripts/voltage_drop.py`.
   Formula: three-phase `dU = sqrt(3) * I * L * (R cos(phi) + X sin(phi))`,
   single-phase `dU = 2 * I * L * (R cos(phi) + X sin(phi))`.
   IEC 60364-5-52 Annex G (informative) gives 3 % lighting / 5 % other uses from a public LV
   supply, and 6 % / 8 % from a private supply; the national code may differ.
5. Short-circuit: the cable withstands the fault energy (k^2 S^2 >= I^2 t) and the fault loop
   impedance lets the device disconnect in time (IEC 60364-4-41).
6. Take the largest section from steps 3-5.

## Drainage and water supply by fixture units

| System | Unit | Flow from units |
|---|---|---|
| EN 12056-2 drainage | discharge unit DU (l/s) per appliance | `Q_ww = K * sqrt(sum DU)`; K about 0.5 (dwellings, offices), 0.7 (hospitals, schools, hotels, restaurants), 1.0 (public toilets, showers), 1.2 (special, e.g. laboratories) |
| EN 806-3 water supply | loading unit LU (1 LU = 0.1 l/s) | design flow read from the standard's LU-to-flow table, then pipe size per material |
| US plumbing codes (IPC, UPC) | DFU (drainage), WSFU (supply) | pipe size from the code's DFU tables; supply demand from the WSFU (Hunter) curve |
| Vietnam | see below | the TCVN in force for the building type |

Steps: count fixtures per stack and branch from the model (plumbing fixture schedule, or
IfcSanitaryTerminal / IfcFlowTerminal by type), sum units per section, convert to flow,
size (`mep_sizing.py pipe` for pressure pipes; code tables and fill ratio for gravity
drainage), then check stack capacity and venting against the code.

## Vietnamese standards (check which edition is in force before citing)

| Topic | Document |
|---|---|
| Ventilation and air conditioning design | TCVN 5687:2024 (replaces the 2010 edition) |
| Fire safety, smoke control | QCVN 06:2022/BXD (with its amendments) |
| Energy efficiency of building services | QCVN 04-3:2026/BXD from 1 Feb 2027 (replaces QCVN 09:2017/BXD); see `energy-modeling` |
| Water supply inside buildings | TCVN 4513:1988 |
| Drainage inside buildings | TCVN 4474:1987 |
| Electrical installation in dwellings and public buildings | TCVN 9206:2012 (equipment), TCVN 9207:2012 (wiring) |

TCVN 5687:2024 and QCVN 04-3:2026/BXD are cited in Circular 61/2026/TT-BXD. The other titles
are listed for lookup only (unverified that each is the current edition).
