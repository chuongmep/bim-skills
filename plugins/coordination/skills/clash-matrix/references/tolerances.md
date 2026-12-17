# Tolerances, clearances and exclusions

## Hard vs clearance

* **Hard (intersection)** finds solids that overlap. The tolerance ignores overlaps
  shallower than the value, which removes modelling noise at joints.
* **Clearance (soft)** finds solids closer than a gap. Use it for insulation not
  modelled, installation space, maintenance access, fire-rated separation and
  thermal movement.
* **Duplicates** finds the same element twice. Run it per model before anything else.

## Recommended starting values

| Pair | Test | Value | Why |
|---|---|---|---|
| Structure x ductwork | hard | 10 mm | penetrations need coordinated openings |
| Structure x ductwork | clearance | 50 mm | insulation, hangers, fire collars |
| Structure x pipework | hard / clearance | 10 mm / 25 mm | sleeves and supports |
| Ductwork x pipework | hard / clearance | 5 mm / 25 mm | insulation thickness |
| Cable tray x any service | clearance | 50 mm | cable pulling and EMC separation |
| Cable tray x hot pipes | clearance | 150 mm | heat (check local regulations) |
| MEP x ceiling grid | hard | 10 mm | ceiling void depth |
| MEP x doors/windows | hard | 10 mm | swing and frames |
| Equipment x any | clearance | manufacturer access zone | maintenance (model the zone as a solid: test 16) |
| MEP x fire-rated walls | hard | 10 mm | openings and firestop details (test 15) |
| Architecture x structure | hard | 10 mm | finishes vs structure |

Treat these as defaults to agree, not as rules from a standard. Local codes and
manufacturer data override them.

## Common exclusions (false positives)

| Situation | Exclude by |
|---|---|
| Insulation vs its own duct or pipe | test the host class only, or select only ceilings: `IfcCovering, PredefinedType=CEILING` (as template test 05 does) |
| Sleeves, fire collars, openings | exclude `IfcOpeningElement` (automatic in ifc_clash.py), sleeve families |
| Structural connections (beam-column, wall-slab) | do not self-test the structural model for intersections; use duplicates only |
| Embedded items (cast-in channels, anchors) | separate class or property filter |
| Pipe/duct to its own fittings | same system: exclude the self-test or use a tolerance above the joint overlap |
| Hangers and supports touching their service | clearance tests only against third-party elements |
| Linked model loaded twice | duplicates test catches it; fix the federation, not the clash |

## Severity

Severity thresholds (penetration depth, `critical_classes` for primary structure,
clearance severity per test) live in the `clash-triage` skill and its `--rules` file.
When the matrix uses larger tolerances at concept stage (H 50), raise the triage
thresholds too, or most results stay `minor`.
