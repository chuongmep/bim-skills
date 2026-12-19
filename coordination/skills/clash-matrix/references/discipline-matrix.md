# Discipline-pair matrix

Legend: **H n** = hard test with n mm tolerance, **C n** = clearance test with n mm gap,
**S** = self-check (duplicates and internal clashes), **-** = usually not tested.
Values are typical starting points for developed/technical design. Agree the final values
in the BIM Execution Plan.

|        | ARC | STR | HVAC | PLU | DRN | FP | ELE |
|---|---|---|---|---|---|---|---|
| **ARC**  | S | H 10 | H 10 | H 10 | H 10 | H 10 | H 10 |
| **STR**  |   | S | H 10 / C 50 | H 10 / C 25 | H 10 / C 25 | H 10 | H 10 |
| **HVAC** |   |   | S | H 5 / C 25 | H 5 / C 25 | H 5 | H 5 / C 50 |
| **PLU**  |   |   |   | S | H 5 | H 5 | H 5 / C 50 |
| **DRN**  |   |   |   |   | S | H 5 | H 5 |
| **FP**   |   |   |   |   |   | S | H 5 |
| **ELE**  |   |   |   |   |   |   | S |

Which test of `assets/clash-matrix.json` covers which cell is written in its
`description`; list the tests with `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-matrix/scripts/matrix_to_table.py` rather than copying
them here. ARC x MEP includes the MEP x fire-rated wall test (openings and firestopping).

## Typical element sets per discipline (IFC)

| Discipline | IFC classes |
|---|---|
| ARC | IfcWall, IfcSlab (non-structural), IfcDoor, IfcWindow, IfcStair, IfcRamp, IfcRailing, IfcCovering (ceilings), IfcCurtainWall |
| STR | IfcBeam, IfcColumn, IfcSlab (structural), IfcWall (load-bearing), IfcFooting, IfcPile, IfcMember, IfcPlate |
| HVAC | IfcDuctSegment, IfcDuctFitting, IfcAirTerminal, IfcDamper, IfcUnitaryEquipment, IfcFan |
| PLU | IfcPipeSegment, IfcPipeFitting, IfcValve, IfcPump, IfcSanitaryTerminal (by system: domestic water) |
| DRN | IfcPipeSegment, IfcPipeFitting (by system: drainage, soil, waste, storm) |
| FP | IfcPipeSegment (sprinkler system), IfcFireSuppressionTerminal |
| ELE | IfcCableCarrierSegment, IfcCableCarrierFitting, IfcLightFixture, IfcElectricDistributionBoard |

Pipes of different systems share one class. Split them by system with a property filter
(`Pset_PipeSegmentTypeCommon.Reference`, a system name property, or the `IfcSystem`
grouping exported by the authoring tool), or by model file when each system is a model.

## Who moves (priority, highest stays)

1. Structure (beams, columns, slabs, walls), with agreed openings and sleeves
2. Architecture fixed elements (cores, stairs, façade)
3. Gravity drainage (falls are fixed)
4. Large ductwork
5. Pressurised pipework (domestic water, chilled/heating water)
6. Sprinkler pipework
7. Cable trays and containment
8. Small services, lighting, terminals

Use the same ranks in triage (`clash-triage` skill, `--rules`) so automation and meeting
decisions agree.

## Phasing

| Stage | Tests |
|---|---|
| Concept / schematic | STR x ARC, main MEP routes vs structure, H 50 |
| Developed design | full matrix, H 10-25, key clearances |
| Technical / construction | full matrix, H 5-10, all clearances, fabrication models |
