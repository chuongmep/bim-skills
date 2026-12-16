---
name: bridge-bim
description: Models bridges with BIM along an alignment - breaking down the bridge (substructure, superstructure, bearings, deck, barriers, approach slabs), placing components by station and offset on the alignment, parametric girders and piers, precast segments and camber, tools (Revit with Dynamo, Civil 3D, OpenBridge, Allplan Bridge, Tekla), IFC 4.3 IfcBridge and bridge parts, linking to structural analysis, reinforcement and fabrication, and inspection and maintenance data. Use when the user models or coordinates a bridge, sets up a bridge BIM workflow, places bridge elements along an alignment, or prepares bridge models for IFC, analysis or asset management. Not for alignment design (alignment-corridor) or structural analysis exchange in general (structural-analysis-exchange in analysis).
---

# Bridge BIM

## 1. Breakdown

| Level | Examples |
|---|---|
| Facility | IfcBridge (with predefined type: girder, arch, cable-stayed, suspension...) |
| Facility parts | Substructure, superstructure, deck, abutments, piers, foundations (IfcBridgePart with usage) |
| Elements | Piles, pile caps, columns, pier caps, bearings, girders, segments, deck slab, barriers, joints, approach slabs |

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

## 5. IFC and handover

* Export IFC 4.3 with IfcBridge and parts, georeferenced; check with
  `ifc_alignment_info.py` (`ifc-infrastructure`).
* Asset data for inspection and maintenance: element ids matching the bridge management
  system, materials, bearing and joint types, inspection access, design life
  (`fm-asset-data` in operations).

## Units

* Check units at each exchange: analysis models often use kN and m, drawings mm, and loads
  in kN/m or kN/m². Record units in the exchange agreement.
* General unit checks: `cad-interop`.
