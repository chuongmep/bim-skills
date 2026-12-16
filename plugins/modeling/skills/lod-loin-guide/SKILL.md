---
name: lod-loin-guide
description: Explains and specifies Level of Development (LOD 100-500, BIMForum LOD Specification), LOD versus LOI versus LOG, and ISO 7817-1 Level of Information Need (geometry, alphanumeric, documentation by purpose, milestone and actor), and builds an element-by-stage LOD/LOIN matrix linked to EIR, BEP and IDS checks, with example rows for walls, doors and ducts. Use when the user writes a LOD or LOIN matrix, sets information requirements per stage, or argues about what a LOD number means. Not for writing the EIR itself (eir-air-oir) or authoring IDS files (ids-authoring).
---

# LOD and Level of Information Need

## 1. Terms

| Term | Means | Source |
|---|---|---|
| LOD (Level of Development) | How far an element's geometry and information can be relied on | BIMForum LOD Specification (check current edition) |
| LOD (Level of Detail) | Older or loose use: how much geometric detail is shown | Informal, regional |
| LOG / LOI | Level of Geometry / Level of Information, split out (UK PAS 1192 era) | Superseded by LOIN in ISO practice |
| LOIN | Level of Information Need: what information is needed, for what purpose, when, by whom | ISO 7817-1 (formerly EN 17412-1; check current version) |

## 2. LOD 100-500 (BIMForum)

| LOD | Element is... | Example (wall) |
|---|---|---|
| 100 | Symbolic or generic; not geometrically reliable | Massing, area |
| 200 | Generic system with approximate size, shape, location | Generic wall, nominal thickness |
| 300 | Specific size, shape, location, orientation; measurable | Wall type with real layers, correct extents |
| 350 | As 300, plus interfaces with other systems | Openings, connections, head/base details coordinated |
| 400 | Fabrication and installation detail | Framing members, fixings, for the fabricator |
| 500 | Field-verified as-built (not a higher detail level) | Verified against site; often defined by the contract |

## 3. LOIN (ISO 7817-1)

Define each requirement with:

* **Purpose:** why the information is needed (cost plan, clash detection, FM handover).
* **Milestone:** the information delivery milestone or stage.
* **Actor:** who supplies it and who receives it.
* **Object:** the element or system (classified, for example with Uniclass; see `uniclass-omniclass`).
* Then the three parts: **geometrical** (detail, dimensionality, location, appearance, parametric behaviour), **alphanumerical** (identification and properties), **documentation** (drawings, datasheets, certificates).

LOIN describes need, not a number; a LOD label is at most a shorthand for its geometry part.

## 4. Build the matrix

Start from [templates/loin-matrix.csv](templates/loin-matrix.csv): one row per element,
classification and stage, with LOD, property sets, documents, supplier, receiver, purpose
and the IDS file that checks it (same columns as `ids-authoring` needs).

1. List elements by classification (rows) and stages or milestones (columns).
2. Per cell: LOD (geometry), required properties (by property set), required documents, responsible party.
3. Tie each requirement to a purpose from the EIR (`eir-air-oir`); drop cells with no purpose.
4. Put the matrix in the BEP or as its appendix (`bep-builder`), and into the MIDP/TIDP (`midp-tidp`).
5. Turn the alphanumeric part into IDS files (`ids-authoring`) and check deliveries with `ids-validation`.

## 5. Example rows

| Element | Stage | LOD | Properties (examples) | Documents | Purpose |
|---|---|---|---|---|---|
| External wall | Concept | 200 | IsExternal, nominal thickness | - | Area, massing |
| External wall | Technical design | 300 | FireRating, ThermalTransmittance, AcousticRating | Wall type sheet | Compliance, cost |
| External wall | Handover | 300 (500 if verified) | Manufacturer, finish | O&M, warranty | FM |
| Door | Developed design | 300 | FireRating, clear width, hand | Door schedule | Regulations, schedule |
| Door | Handover | 300 | Manufacturer, model, serial, hardware set | Datasheet, warranty | FM, COBie |
| Duct (main) | Developed design | 200-300 | System, size, flow | - | Space allocation |
| Duct (main) | Construction | 350-400 | Insulation, hangers, joints | Shop drawings | Coordination, fabrication |

## 6. Common misunderstandings

* **"The model is LOD 300."** LOD applies per element and stage, never to a whole model.
* **LOD 400 is not "more accurate 300";** it is fabrication content, usually by the trade contractor.
* **LOD 500 is about verification,** not geometry detail; the BIMForum spec itself does not define it in depth (check current edition).
* **Higher LOD everywhere is not better:** it costs time and file size with no purpose.
* **Geometry and information progress separately:** a LOD 200 object may need full FM data, and vice versa.
* **Regional terms differ;** state which definition the contract uses. Vietnam: see
  `vietnam-bim` for the LOD terms in the Ministry of Construction guidance.
