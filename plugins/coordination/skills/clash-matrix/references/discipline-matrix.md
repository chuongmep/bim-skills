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

In `templates/clash-matrix.json`: the H cells are tests 01-08, STR x HVAC C 50 is test 09
(all MEP under slabs and beams), STR x PLU/DRN C 25 is 11, HVAC x PLU/DRN C 25 is 12,
HVAC x ELE C 50 is 13 and PLU x ELE C 50 is 14. Tests 11-14 ship with `"enabled": false`;
switch them on when the BEP asks for clearances. Change both together.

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
