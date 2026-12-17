---
name: bridge-bim
description: "Models bridges with BIM along an alignment - breaking down the bridge (substructure, superstructure, bearings, deck, barriers, approach slabs), placing components by station and offset on the alignment (with a script that converts station/offset to coordinates from LandXML), parametric girders and piers, precast segments and camber, tools (Revit with Dynamo, Civil 3D, OpenBridge, Allplan Bridge, Tekla), IFC 4.3 IfcBridge, bridge parts (PredefinedType) and element classes, linking to structural analysis, reinforcement and fabrication, and inspection and maintenance data. Use when the user models or coordinates a bridge, sets up a bridge BIM workflow, places bridge elements along an alignment, or prepares bridge models for IFC, analysis or asset management. Not for alignment design (alignment-corridor) or structural analysis exchange in general (structural-analysis-exchange in analysis)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Bridge BIM

## 1. Breakdown

| Level | Examples |
|---|---|
| Facility | IfcBridge, PredefinedType GIRDER, ARCHED, CABLE_STAYED, SUSPENSION, TRUSS, CULVERT... |
| Facility parts | IfcBridgePart, PredefinedType SUPERSTRUCTURE, SUBSTRUCTURE, DECK, DECK_SEGMENT, PIER, PIER_SEGMENT, ABUTMENT, FOUNDATION, PYLON; `UsageType` LONGITUDINAL (spans along the bridge) or VERTICAL (layers) |
| Elements | Piles, pile caps, columns, pier caps, bearings, girders, segments, deck slab, barriers, joints, approach slabs |

IFC 4.3 classes for the elements (enumerations from IFC4X3_ADD2):

| Element | Class and PredefinedType |
|---|---|
| Piles, caissons | IfcPile (BORED, DRIVEN...), IfcCaissonFoundation (both IfcDeepFoundation) |
| Pile cap, spread footing | IfcFooting PILE_CAP, PAD_FOOTING |
| Pier column | IfcColumn PIERSTEM, PIERSTEM_SEGMENT |
| Pier cap, girder, diaphragm, edge beam | IfcBeam PIERCAP, GIRDER_SEGMENT, DIAPHRAGM, EDGEBEAM |
| Bearing | IfcBearing (POT, ELASTOMERIC, SPHERICAL...) |
| Deck slab, approach slab | IfcSlab (FLOOR or USERDEFINED for the deck), APPROACH_SLAB |
| Barrier, parapet | IfcRailing GUARDRAIL, or IfcWall for concrete parapets |
| Expansion joint | IfcDiscreteAccessory EXPANSION_JOINT_DEVICE |
| Prestressing | IfcTendon (STRAND, BAR, WIRE), IfcTendonAnchor |
| Stay and suspension cables | IfcMember STAY_CABLE, SUSPENSION_CABLE, SUSPENDER |

Agree this breakdown with the structural team and the client's asset system before
modelling; it drives naming, quantities, 4D and asset data.

## 2. Alignment-driven modelling

* The bridge follows the road or rail alignment (`alignment-corridor`): place piers,
  bearings and girder ends by **station and offset**, not by free coordinates.
* Deck geometry follows the profile, superelevation and crossfall; girders follow the
  deck with haunch adjustments.
* Use parametric families or components (Dynamo, Allplan Bridge, OpenBridge) driven by a
  table of stations, skews, lengths and heights; a design change updates the table, not
  the elements by hand.
* Keep camber and precamber as data (values per point or segment), with the
  construction stage they refer to.

Compute setting-out coordinates for a table of stations and offsets (offset positive to
the right; Line, Curve and clothoid Spiral elements, so piers on transitions are placed
too), with the profile elevation at each station (`design_z`) when the LandXML has a
vertical profile:

```bash
uv run scripts/place_by_station.py road.xml piers.csv --output piers_xy.csv
```

**Verify the placement:** export a pier and bearing schedule from the model (id,
station, offset, top elevation, skew) and compare it row by row with the design table
and with the script output (easting, northing, and `design_z` minus the agreed depth from
the profile grade line to the element top); differences above the agreed tolerance (e.g.
5 mm) are modelling errors. Check skews at abutments and the span
lengths between bearing lines. A spiral whose computed end misses its End point is
reported per row: fix the LandXML before using its stations.

## 3. Tools (check current capabilities)

| Tool | Typical use |
|---|---|
| Revit + Dynamo | Parametric piers, girders and decks along a Civil 3D alignment |
| Civil 3D | Alignment, profile, corridor approaches, bridge objects in recent versions |
| Bentley OpenBridge | Alignment-based bridge modelling and analysis links |
| Allplan Bridge | Parametric bridge modelling, construction stages, reinforcement |
| Tekla Structures | Steel and precast detailing, reinforcement, fabrication |

## 4. Analysis, reinforcement and fabrication

* Exchange with analysis following `structural-analysis-exchange`; the analytical line
  model of a bridge usually comes from the alignment and girder layout.
* Reinforcement in the model only where the LOD requires it (heavy files); otherwise
  in drawings and schedules.
* Precast segments: unique ids, casting data, match-cast relations, erection sequence
  (`4d-scheduling` in construction).
* Design checks follow the bridge design code the project uses (the national code,
  AASHTO LRFD or a Eurocode): cite it with its edition; this skill does not summarise
  design codes.

## 5. IFC and handover

* Export IFC 4.3 with IfcBridge and parts, georeferenced; check with
  `ifc_alignment_info.py` (`ifc-infrastructure`).
* Asset data for inspection and maintenance: element ids matching the bridge management
  system, materials, bearing and joint types, inspection access, design life
  (`fm-asset-data` in operations).

## Units

* Analysis models often use kN and m, drawings mm, loads kN/m or kN/m²; record the
  units in the exchange agreement. Stations and offsets use the LandXML linear unit.

## Pitfalls

* `design_z` is the profile grade elevation at the alignment, without crossfall or
  superelevation at the offset: add them before comparing it with an element top.
* Offset sign: the script takes positive to the right of the alignment direction; a table
  from a tool or drawing with left-positive offsets mirrors every pier.
* Skew: agree whether it is measured from the normal to the alignment or from the
  alignment itself, and record it in the design table; the two give complementary angles.
* Camber values without the construction stage they refer to (casting shape, after
  prestress, final) put the deck at the wrong level.
